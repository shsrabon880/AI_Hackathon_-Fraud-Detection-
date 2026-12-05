import json
import secrets
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, verify_csrf_if_cookie_auth, write_audit_log
from app.api.v1.notifications import emit_notification
from app.core.security import decrypt_sensitive, encrypt_sensitive, mask_account
from app.data.banking_directory import INSTITUTION_CATEGORIES, seed_global_banking_directory
from app.db.database import get_db
from app.db.seed import ensure_user_connectors
from app.models.models import (
    ConnectionProvider,
    Connector,
    DirectoryCountry,
    DirectoryInstitution,
    User,
    UserConnectedAccount,
)
from app.schemas.schemas import (
    ConnectedAccountPermissionsUpdate,
    ConnectorActionRequest,
    DirectoryOAuthAuthorizeRequest,
    DirectoryOAuthCallbackRequest,
)
from app.services.cache_store import cache_get_json, cache_set_json

router = APIRouter(prefix="/connectors", tags=["Financial Connectors & Global Banking Directory"])

SANDBOX_CAPABLE_CODES = {"city_bank", "brac_bank", "ebl", "dbbl", "bkash", "nagad", "rocket", "upay"}
ZERO_CREDENTIAL_NOTICE = (
    "Zero-Credential Policy: FraudShield never requests, collects, or stores banking passwords, "
    "internet banking credentials, bKash/Nagad/upay PINs, OTPs, or card CVVs."
)


def ensure_directory_seeded(db: Session) -> None:
    """Guarantee verified country/institution directory rows exist even on fresh test DBs."""
    if db.query(DirectoryCountry).count() == 0:
        seed_global_banking_directory(db)


def _format_masked_ref(raw_label: Optional[str]) -> str:
    """Return strictly masked last-4 account reference regardless of input length."""
    cleaned = "".join(ch for ch in (raw_label or "").strip() if ch.isalnum())
    if not cleaned:
        return f"****{secrets.randbelow(8999) + 1000}"
    if len(cleaned) <= 4:
        return f"****{cleaned}"
    return mask_account(cleaned)


def _backfill_legacy_connected_once(db: Session, user_id: int) -> None:
    """One-time upgrade helper migrating legacy Connected Connectors if no UserConnectedAccount row exists."""
    legacy_rows = (
        db.query(Connector)
        .filter(Connector.user_id == user_id, Connector.connection_status == "Connected")
        .all()
    )
    if not legacy_rows:
        return
    existing_inst_ids = {
        a.institution_id
        for a in db.query(UserConnectedAccount).filter(UserConnectedAccount.user_id == user_id).all()
    }
    inst_by_legacy = {
        i.legacy_code: i
        for i in db.query(DirectoryInstitution).filter(DirectoryInstitution.legacy_code.isnot(None)).all()
    }
    added = False
    for c in legacy_rows:
        inst = inst_by_legacy.get(c.institution_code)
        if not inst or inst.institution_id in existing_inst_ids:
            continue
        db.add(
            UserConnectedAccount(
                user_id=user_id,
                institution_id=inst.institution_id,
                country_code=inst.country_code,
                masked_account_reference=c.masked_account or "****1001",
                account_type="Personal MFS Wallet" if c.category == "mfs" else "Checking / Current",
                authorization_status="Connected",
                granted_permissions_json=c.data_sources_json,
                token_reference_encrypted=encrypt_sensitive(f"migrated_tok_{c.institution_code}"),
                is_sandbox=c.is_sandbox,
                last_sync_at=c.last_sync_at or datetime.now(timezone.utc),
            )
        )
        added = True
    if added:
        db.commit()


def _serialize_connector(c: Connector) -> dict:
    sandbox_ok = c.institution_code in SANDBOX_CAPABLE_CODES
    return {
        "id": c.id,
        "institution_code": c.institution_code,
        "institution_name": c.institution_name,
        "category": c.category,
        "connection_status": c.connection_status,
        "connection_method": c.connection_method,
        "is_sandbox": c.is_sandbox,
        "live_api_supported": False,
        "integration_status": "Sandbox Simulation Available" if sandbox_ok else "Integration Not Available Yet",
        "masked_account": c.masked_account,
        "data_sources": json.loads(c.data_sources_json or "[]"),
        "last_sync_at": c.last_sync_at,
        "security_notice": ZERO_CREDENTIAL_NOTICE,
    }


def _serialize_institution(
    inst: DirectoryInstitution,
    prov: Optional[ConnectionProvider],
    country: Optional[DirectoryCountry],
    connected_acc: Optional[UserConnectedAccount] = None,
) -> dict:
    sandbox_ok = bool(prov and prov.sandbox_availability)
    prod_ok = bool(prov and prov.production_availability)
    connectable = sandbox_ok or prod_ok
    if prod_ok:
        availability_label = "Official OAuth Ready"
    elif sandbox_ok:
        availability_label = "Sandbox Simulation Available"
    else:
        availability_label = "Direct Connection Not Available"

    return {
        "institution_id": inst.institution_id,
        "legacy_code": inst.legacy_code,
        "country_code": inst.country_code,
        "country_name": country.official_name if country else inst.country_code,
        "country_flag": country.flag_emoji if country else "",
        "official_name": inst.official_name,
        "short_name": inst.short_name,
        "institution_type": inst.institution_type,
        "official_website": inst.official_website,
        "support_website": inst.support_website,
        "support_contact": inst.support_contact,
        "logo_source": inst.logo_source if inst.logo_verified else None,
        "logo_verified": bool(inst.logo_verified and inst.logo_source),
        "official_data_source": inst.official_data_source,
        "verification_status": inst.verification_status,
        "last_verified_date": inst.last_verified_date,
        "account_types": json.loads(inst.account_types_json or "[]"),
        "connectable": connectable,
        "connection_status": connected_acc.authorization_status if connected_acc else "Not Connected",
        "connected_account": _serialize_connected_account(connected_acc, inst, country) if connected_acc else None,
        "provider": {
            "provider_name": prov.provider_name if prov else "Statement Ingestion",
            "integration_type": prov.integration_type if prov else "Manual Statement Upload",
            "api_availability": bool(prov and prov.api_availability),
            "sandbox_availability": sandbox_ok,
            "production_availability": prod_ok,
            "documentation_url": prov.documentation_url if prov else None,
            "oauth_authorize_url": prov.oauth_authorize_url if prov else None,
            "integration_status": availability_label,
            "supported_scopes": json.loads(prov.supported_scopes_json) if prov else ["Transaction History", "Account Statements"],
            "notes": prov.notes if prov else "",
        },
        "security_notice": ZERO_CREDENTIAL_NOTICE,
    }


def _serialize_connected_account(
    acc: UserConnectedAccount,
    inst: Optional[DirectoryInstitution],
    country: Optional[DirectoryCountry],
) -> dict:
    return {
        "id": acc.id,
        "institution_id": acc.institution_id,
        "institution_name": inst.official_name if inst else acc.institution_id,
        "short_name": inst.short_name if inst else acc.institution_id,
        "institution_type": inst.institution_type if inst else "Financial Institution",
        "logo_source": inst.logo_source if (inst and inst.logo_verified) else None,
        "logo_verified": bool(inst and inst.logo_verified and inst.logo_source),
        "country_code": acc.country_code,
        "country_name": country.official_name if country else acc.country_code,
        "country_flag": country.flag_emoji if country else "",
        "masked_account_reference": acc.masked_account_reference,
        "account_type": acc.account_type,
        "authorization_status": acc.authorization_status,
        "granted_permissions": json.loads(acc.granted_permissions_json or "[]"),
        "token_active": bool(acc.token_reference_encrypted) and acc.authorization_status == "Connected",
        "is_sandbox": acc.is_sandbox,
        "last_sync_at": acc.last_sync_at,
        "created_at": acc.created_at,
        "revoked_at": acc.revoked_at,
    }


def _sync_legacy_connector(
    db: Session,
    user_id: int,
    inst: DirectoryInstitution,
    *,
    connected: bool,
    masked_account: Optional[str] = None,
    is_sandbox: bool = True,
    now: Optional[datetime] = None,
) -> None:
    """Keep legacy Connector table synchronized when user connects/disconnects a mapped institution."""
    if not inst.legacy_code:
        return
    ensure_user_connectors(db, user_id, connect_defaults=False)
    conn = (
        db.query(Connector)
        .filter(Connector.user_id == user_id, Connector.institution_code == inst.legacy_code)
        .first()
    )
    if not conn:
        return
    if connected:
        conn.connection_status = "Connected"
        conn.is_sandbox = is_sandbox
        if masked_account:
            conn.masked_account = masked_account
        conn.last_sync_at = now or datetime.now(timezone.utc)
    else:
        conn.connection_status = "Not Connected"


# ==============================================================================
# GLOBAL BANKING DIRECTORY ENDPOINTS
# ==============================================================================

@router.get("/directory/countries")
def list_directory_countries(
    lang: str = Query(default="en", min_length=2, max_length=8),
    search: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return active directory countries prioritized for the user's selected website language."""
    ensure_directory_seeded(db)
    cache_key = "dir:countries:v1"
    cached = cache_get_json(cache_key)
    if cached is None:
        countries = db.query(DirectoryCountry).filter(DirectoryCountry.is_active == True).all()  # noqa: E712
        insts = db.query(DirectoryInstitution).all()
        provs = {p.institution_id: p for p in db.query(ConnectionProvider).all()}

        counts_by_country = {}
        for i in insts:
            bucket = counts_by_country.setdefault(i.country_code, {"total": 0, "supported": 0})
            bucket["total"] += 1
            p = provs.get(i.institution_id)
            if p and (p.sandbox_availability or p.production_availability):
                bucket["supported"] += 1

        cached = []
        for c in countries:
            stats = counts_by_country.get(c.country_code, {"total": 0, "supported": 0})
            cached.append(
                {
                    "country_code": c.country_code,
                    "official_name": c.official_name,
                    "flag_emoji": c.flag_emoji,
                    "currency_code": c.currency_code,
                    "official_languages": json.loads(c.official_languages_json or '["en"]'),
                    "localized_names": json.loads(c.localized_names_json or "{}"),
                    "regulator_name": c.regulator_name,
                    "regulator_url": c.regulator_url,
                    "open_banking_framework": c.open_banking_framework,
                    "total_institutions": stats["total"],
                    "supported_institutions": stats["supported"],
                }
            )
        cache_set_json(cache_key, cached, ttl_seconds=300)

    lang_clean = (lang or "en").lower().strip()[:5]
    q = (search or "").strip().lower()
    enriched = []
    for item in cached:
        loc_map = item.get("localized_names", {})
        display_name = loc_map.get(lang_clean) or item["official_name"]
        langs = item.get("official_languages", [])
        is_priority = lang_clean in langs

        if q:
            haystack = " ".join(
                [item["country_code"], item["official_name"], display_name, *loc_map.values()]
            ).lower()
            if q not in haystack:
                continue

        enriched.append({**item, "display_name": display_name, "is_language_priority": is_priority})

    # Prioritize countries matching active language near the top, then alphabetical by display_name
    enriched.sort(
        key=lambda c: (
            0 if c["is_language_priority"] else 1,
            c["official_languages"].index(lang_clean) if lang_clean in c["official_languages"] else 99,
            c["display_name"].lower(),
        )
    )
    return {"countries": enriched, "categories": INSTITUTION_CATEGORIES, "active_language": lang_clean}


@router.get("/directory/institutions")
def list_directory_institutions(
    country_code: str = Query(default="BD", min_length=2, max_length=4),
    category: Optional[str] = Query(default=None),
    availability: str = Query(default="all", pattern="^(all|supported|statement_only)$"),
    search: Optional[str] = Query(default=None),
    sort: str = Query(default="availability", pattern="^(availability|alpha)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Load verified banks, digital banks, e-banks, and MFS providers for a selected country."""
    ensure_directory_seeded(db)
    _backfill_legacy_connected_once(db, user.id)
    code_upper = country_code.strip().upper()
    country = db.query(DirectoryCountry).filter(DirectoryCountry.country_code == code_upper).first()
    if not country:
        raise HTTPException(status_code=404, detail=f"Country '{code_upper}' was not found in the directory.")

    insts = (
        db.query(DirectoryInstitution)
        .filter(DirectoryInstitution.country_code == code_upper)
        .order_by(DirectoryInstitution.official_name.asc())
        .all()
    )
    prov_map = {
        p.institution_id: p
        for p in db.query(ConnectionProvider)
        .filter(ConnectionProvider.institution_id.in_([i.institution_id for i in insts] or [""]))
        .all()
    }
    user_accounts = {
        a.institution_id: a
        for a in db.query(UserConnectedAccount)
        .filter(
            UserConnectedAccount.user_id == user.id,
            UserConnectedAccount.country_code == code_upper,
            UserConnectedAccount.authorization_status == "Connected",
        )
        .all()
    }

    q = (search or "").strip().lower()
    cat_filter = (category or "").strip()
    results = []
    category_counts = {cat: 0 for cat in INSTITUTION_CATEGORIES}
    supported_count = 0

    for inst in insts:
        prov = prov_map.get(inst.institution_id)
        if inst.institution_type in category_counts:
            category_counts[inst.institution_type] += 1
        is_conn_avail = bool(prov and (prov.sandbox_availability or prov.production_availability))
        if is_conn_avail:
            supported_count += 1

        if cat_filter and cat_filter != "all" and inst.institution_type != cat_filter:
            continue
        if availability == "supported" and not is_conn_avail:
            continue
        if availability == "statement_only" and is_conn_avail:
            continue
        if q:
            haystack = f"{inst.official_name} {inst.short_name} {inst.institution_type} {inst.official_website}".lower()
            if q not in haystack:
                continue

        results.append(_serialize_institution(inst, prov, country, user_accounts.get(inst.institution_id)))

    if sort == "availability":
        results.sort(
            key=lambda x: (
                0 if x["connection_status"] == "Connected" else 1,
                0 if x["connectable"] else 1,
                x["official_name"].lower(),
            )
        )
    else:
        results.sort(key=lambda x: x["official_name"].lower())

    return {
        "country": {
            "country_code": country.country_code,
            "official_name": country.official_name,
            "flag_emoji": country.flag_emoji,
            "currency_code": country.currency_code,
            "regulator_name": country.regulator_name,
            "regulator_url": country.regulator_url,
            "open_banking_framework": country.open_banking_framework,
            "localized_names": json.loads(country.localized_names_json or "{}"),
        },
        "total_verified": len(insts),
        "supported_count": supported_count,
        "category_counts": category_counts,
        "items": results,
    }


@router.get("/directory/institutions/{institution_id}")
def get_institution_details(
    institution_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return full verified regulatory details, support info, and connection capability for an institution."""
    ensure_directory_seeded(db)
    inst = db.query(DirectoryInstitution).filter(DirectoryInstitution.institution_id == institution_id).first()
    if not inst:
        raise HTTPException(status_code=404, detail="Financial institution not found.")
    prov = db.query(ConnectionProvider).filter(ConnectionProvider.institution_id == institution_id).first()
    country = db.query(DirectoryCountry).filter(DirectoryCountry.country_code == inst.country_code).first()
    acc = (
        db.query(UserConnectedAccount)
        .filter(
            UserConnectedAccount.user_id == user.id,
            UserConnectedAccount.institution_id == institution_id,
            UserConnectedAccount.authorization_status == "Connected",
        )
        .first()
    )
    return _serialize_institution(inst, prov, country, acc)


# ==============================================================================
# ZERO-CREDENTIAL OAUTH 2.0 / SANDBOX AUTHORIZATION & ACCOUNT MANAGEMENT
# ==============================================================================

@router.post("/directory/{institution_id}/authorize")
def initiate_institution_authorization(
    institution_id: str,
    payload: DirectoryOAuthAuthorizeRequest,
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    """
    Step 1 of Authorized OAuth 2.0 / Open Banking Consent.
    Strictly forbids unsupported institutions and never requests banking passwords, PINs, or OTPs.
    """
    ensure_directory_seeded(db)
    inst = db.query(DirectoryInstitution).filter(DirectoryInstitution.institution_id == institution_id).first()
    if not inst:
        raise HTTPException(status_code=404, detail="Institution not found.")
    prov = db.query(ConnectionProvider).filter(ConnectionProvider.institution_id == institution_id).first()
    if not prov or (not prov.sandbox_availability and not prov.production_availability):
        raise HTTPException(
            status_code=400,
            detail=f"{inst.official_name}: Direct Connection Not Available. Visit {inst.official_website} or upload an authorized statement instead.",
        )

    state = secrets.token_urlsafe(24)
    masked_ref = _format_masked_ref(payload.account_label)
    pending_ctx = {
        "user_id": user.id,
        "institution_id": inst.institution_id,
        "country_code": inst.country_code,
        "account_type": payload.account_type,
        "masked_account_reference": masked_ref,
        "requested_permissions": payload.requested_permissions,
        "is_sandbox": not prov.production_availability,
    }
    cache_set_json(f"oauth_pending:{state}", pending_ctx, ttl_seconds=600)

    write_audit_log(
        db,
        user_id=user.id,
        actor_email=user.email,
        action="CONNECTOR_OAUTH_INITIATED",
        resource_type="directory_institution",
        resource_id=institution_id,
        details={"is_sandbox": pending_ctx["is_sandbox"], "scopes": payload.requested_permissions},
    )

    return {
        "state": state,
        "institution_id": inst.institution_id,
        "institution_name": inst.official_name,
        "authorization_mode": "production_oauth2" if prov.production_availability else "sandbox_oauth2",
        "is_sandbox": not prov.production_availability,
        "provider_name": prov.provider_name,
        "official_authorization_url": prov.oauth_authorize_url or prov.documentation_url or inst.official_website,
        "account_type": payload.account_type,
        "masked_account_reference": masked_ref,
        "requested_permissions": payload.requested_permissions,
        "security_notice": ZERO_CREDENTIAL_NOTICE,
    }


@router.post("/directory/{institution_id}/callback")
def complete_institution_authorization(
    institution_id: str,
    payload: DirectoryOAuthCallbackRequest,
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    """Step 2 of OAuth Authorization: verify state, mint encrypted token reference, and record consent."""
    ensure_directory_seeded(db)
    pending = cache_get_json(f"oauth_pending:{payload.state}")
    if not pending or pending.get("user_id") != user.id or pending.get("institution_id") != institution_id:
        raise HTTPException(status_code=400, detail="Invalid or expired OAuth authorization state.")

    # Consume state cleanly so it cannot be replayed
    cache_set_json(f"oauth_pending:{payload.state}", {}, ttl_seconds=1)

    inst = db.query(DirectoryInstitution).filter(DirectoryInstitution.institution_id == institution_id).first()
    country = db.query(DirectoryCountry).filter(DirectoryCountry.country_code == inst.country_code).first() if inst else None
    if not inst:
        raise HTTPException(status_code=404, detail="Institution not found.")

    if payload.decision == "reject":
        write_audit_log(
            db,
            user_id=user.id,
            actor_email=user.email,
            action="CONNECTOR_OAUTH_REJECTED",
            resource_type="directory_institution",
            resource_id=institution_id,
        )
        return {"status": "rejected", "institution_id": institution_id}

    now = datetime.now(timezone.utc)
    opaque_token = f"fs_tok_{secrets.token_urlsafe(24)}"
    encrypted_tok = encrypt_sensitive(opaque_token)
    masked_ref = _format_masked_ref(payload.account_label) if payload.account_label else pending["masked_account_reference"]
    scopes = payload.granted_permissions or pending["requested_permissions"]

    acc = (
        db.query(UserConnectedAccount)
        .filter(
            UserConnectedAccount.user_id == user.id,
            UserConnectedAccount.institution_id == institution_id,
        )
        .order_by(UserConnectedAccount.id.desc())
        .first()
    )
    if not acc:
        acc = UserConnectedAccount(
            user_id=user.id,
            institution_id=institution_id,
            country_code=inst.country_code,
        )
        db.add(acc)

    acc.masked_account_reference = masked_ref
    acc.account_type = pending["account_type"]
    acc.authorization_status = "Connected"
    acc.granted_permissions_json = json.dumps(scopes)
    acc.token_reference_encrypted = encrypted_tok
    acc.oauth_state = None
    acc.is_sandbox = bool(pending["is_sandbox"])
    acc.last_sync_at = now
    acc.revoked_at = None

    _sync_legacy_connector(
        db,
        user.id,
        inst,
        connected=True,
        masked_account=masked_ref,
        is_sandbox=acc.is_sandbox,
        now=now,
    )
    db.commit()
    db.refresh(acc)

    emit_notification(
        db,
        user_id=user.id,
        category="connection",
        severity="info",
        title=f"Account Connected: {inst.official_name}",
        message=f"{'Sandbox' if acc.is_sandbox else 'OAuth'} connection authorized for {masked_ref} ({', '.join(scopes)}).",
    )
    write_audit_log(
        db,
        user_id=user.id,
        actor_email=user.email,
        action="CONNECTOR_CONNECTED",
        resource_type="user_connected_account",
        resource_id=str(acc.id),
        details={
            "institution_id": institution_id,
            "country_code": inst.country_code,
            "is_sandbox": acc.is_sandbox,
            "masked_account": masked_ref,
            "granted_permissions": scopes,
        },
    )
    return {
        "status": "connected",
        "account": _serialize_connected_account(acc, inst, country),
    }


@router.get("/accounts")
def list_connected_accounts(
    include_disconnected: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List connected financial accounts strictly isolated by authenticated user_id."""
    ensure_directory_seeded(db)
    _backfill_legacy_connected_once(db, user.id)
    q = db.query(UserConnectedAccount).filter(UserConnectedAccount.user_id == user.id)
    if not include_disconnected:
        q = q.filter(UserConnectedAccount.authorization_status == "Connected")
    rows = q.order_by(UserConnectedAccount.last_sync_at.desc(), UserConnectedAccount.id.desc()).all()

    inst_map = {i.institution_id: i for i in db.query(DirectoryInstitution).all()}
    country_map = {c.country_code: c for c in db.query(DirectoryCountry).all()}
    return {
        "items": [
            _serialize_connected_account(a, inst_map.get(a.institution_id), country_map.get(a.country_code))
            for a in rows
        ]
    }


@router.post("/accounts/{account_id}/refresh")
def refresh_connected_account(
    account_id: int,
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    """Refresh data synchronization for an active authorized account (blocked if disconnected/revoked)."""
    acc = (
        db.query(UserConnectedAccount)
        .filter(UserConnectedAccount.id == account_id, UserConnectedAccount.user_id == user.id)
        .first()
    )
    if not acc:
        raise HTTPException(status_code=404, detail="Connected account not found.")
    if acc.authorization_status != "Connected" or not acc.token_reference_encrypted:
        raise HTTPException(
            status_code=409,
            detail="Authorization was disconnected or revoked. Re-authorize before syncing.",
        )
    if not decrypt_sensitive(acc.token_reference_encrypted):
        raise HTTPException(status_code=401, detail="Stored authorization token is invalid or revoked.")

    now = datetime.now(timezone.utc)
    acc.last_sync_at = now
    inst = db.query(DirectoryInstitution).filter(DirectoryInstitution.institution_id == acc.institution_id).first()
    country = db.query(DirectoryCountry).filter(DirectoryCountry.country_code == acc.country_code).first()
    if inst:
        _sync_legacy_connector(db, user.id, inst, connected=True, masked_account=acc.masked_account_reference, is_sandbox=acc.is_sandbox, now=now)
    db.commit()
    db.refresh(acc)

    write_audit_log(
        db,
        user_id=user.id,
        actor_email=user.email,
        action="CONNECTOR_SYNCED",
        resource_type="user_connected_account",
        resource_id=str(acc.id),
    )
    return _serialize_connected_account(acc, inst, country)


@router.patch("/accounts/{account_id}/permissions")
def update_connected_account_permissions(
    account_id: int,
    payload: ConnectedAccountPermissionsUpdate,
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    """Update granted data-access scopes for a user-owned connected account."""
    acc = (
        db.query(UserConnectedAccount)
        .filter(UserConnectedAccount.id == account_id, UserConnectedAccount.user_id == user.id)
        .first()
    )
    if not acc:
        raise HTTPException(status_code=404, detail="Connected account not found.")
    if acc.authorization_status != "Connected":
        raise HTTPException(status_code=409, detail="Cannot edit permissions for a disconnected account.")

    acc.granted_permissions_json = json.dumps(payload.granted_permissions)
    db.commit()
    db.refresh(acc)

    inst = db.query(DirectoryInstitution).filter(DirectoryInstitution.institution_id == acc.institution_id).first()
    country = db.query(DirectoryCountry).filter(DirectoryCountry.country_code == acc.country_code).first()
    write_audit_log(
        db,
        user_id=user.id,
        actor_email=user.email,
        action="CONNECTOR_PERMISSIONS_UPDATED",
        resource_type="user_connected_account",
        resource_id=str(acc.id),
        details={"granted_permissions": payload.granted_permissions},
    )
    return _serialize_connected_account(acc, inst, country)


@router.post("/accounts/{account_id}/disconnect")
def disconnect_connected_account(
    account_id: int,
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    """Revoke server-side authorization token and disconnect account cleanly."""
    acc = (
        db.query(UserConnectedAccount)
        .filter(UserConnectedAccount.id == account_id, UserConnectedAccount.user_id == user.id)
        .first()
    )
    if not acc:
        raise HTTPException(status_code=404, detail="Connected account not found.")

    now = datetime.now(timezone.utc)
    acc.authorization_status = "Disconnected"
    acc.token_reference_encrypted = None
    acc.revoked_at = now

    inst = db.query(DirectoryInstitution).filter(DirectoryInstitution.institution_id == acc.institution_id).first()
    country = db.query(DirectoryCountry).filter(DirectoryCountry.country_code == acc.country_code).first()
    if inst:
        _sync_legacy_connector(db, user.id, inst, connected=False)
    db.commit()
    db.refresh(acc)

    inst_name = inst.official_name if inst else acc.institution_id
    emit_notification(
        db,
        user_id=user.id,
        category="connection",
        severity="warning",
        title=f"Account Disconnected: {inst_name}",
        message=f"Authorization token revoked and {inst_name} ({acc.masked_account_reference}) disconnected.",
    )
    write_audit_log(
        db,
        user_id=user.id,
        actor_email=user.email,
        action="CONNECTOR_DISCONNECTED",
        resource_type="user_connected_account",
        resource_id=str(acc.id),
        details={"institution_id": acc.institution_id},
    )
    return _serialize_connected_account(acc, inst, country)


# ==============================================================================
# LEGACY CONNECTOR ENDPOINTS (Preserved for existing tests & integrations)
# ==============================================================================

@router.get("")
def list_connectors(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ensure_user_connectors(db, user.id, connect_defaults=False)
    items = db.query(Connector).filter(Connector.user_id == user.id).order_by(Connector.id.asc()).all()
    return {"items": [_serialize_connector(c) for c in items]}


@router.post("/{institution_code}/connect")
def connect_institution(
    institution_code: str,
    payload: ConnectorActionRequest,
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    ensure_user_connectors(db, user.id, connect_defaults=False)
    conn = (
        db.query(Connector)
        .filter(Connector.user_id == user.id, Connector.institution_code == institution_code)
        .first()
    )
    if not conn:
        raise HTTPException(status_code=404, detail="Institution connector not found.")

    if conn.institution_code not in SANDBOX_CAPABLE_CODES:
        raise HTTPException(
            status_code=400,
            detail=f"{conn.institution_name}: Integration Not Available Yet. Please upload an authorized CSV or PDF statement instead.",
        )

    now = datetime.now(timezone.utc)
    conn.connection_status = "Connected"
    conn.is_sandbox = payload.is_sandbox
    conn.masked_account = mask_account(payload.masked_account or f"0000{conn.id:04d}")
    conn.last_sync_at = now

    inst = db.query(DirectoryInstitution).filter(DirectoryInstitution.legacy_code == institution_code).first()
    if inst:
        acc = (
            db.query(UserConnectedAccount)
            .filter(UserConnectedAccount.user_id == user.id, UserConnectedAccount.institution_id == inst.institution_id)
            .first()
        )
        if not acc:
            acc = UserConnectedAccount(
                user_id=user.id,
                institution_id=inst.institution_id,
                country_code=inst.country_code,
                account_type="Personal MFS Wallet" if conn.category == "mfs" else "Checking / Current",
            )
            db.add(acc)
        acc.masked_account_reference = conn.masked_account
        acc.authorization_status = "Connected"
        acc.granted_permissions_json = conn.data_sources_json
        acc.token_reference_encrypted = encrypt_sensitive(f"legacy_tok_{secrets.token_urlsafe(12)}")
        acc.is_sandbox = payload.is_sandbox
        acc.last_sync_at = now
        acc.revoked_at = None

    db.commit()

    emit_notification(
        db,
        user_id=user.id,
        category="connection",
        severity="info",
        title=f"Account Connected: {conn.institution_name}",
        message=f"Authorized sandbox connector linked for masked reference {conn.masked_account}.",
    )
    write_audit_log(
        db,
        user_id=user.id,
        actor_email=user.email,
        action="CONNECTOR_CONNECTED",
        resource_type="connector",
        resource_id=institution_code,
        details={"is_sandbox": conn.is_sandbox, "masked_account": conn.masked_account},
    )
    return _serialize_connector(conn)


@router.post("/{institution_code}/sync")
def sync_institution(
    institution_code: str,
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    conn = (
        db.query(Connector)
        .filter(Connector.user_id == user.id, Connector.institution_code == institution_code)
        .first()
    )
    if not conn:
        raise HTTPException(status_code=404, detail="Connector not found.")
    if conn.connection_status != "Connected":
        raise HTTPException(status_code=400, detail="Connect this institution before syncing.")

    now = datetime.now(timezone.utc)
    conn.last_sync_at = now
    db.commit()
    return _serialize_connector(conn)


@router.post("/{institution_code}/disconnect")
def disconnect_institution(
    institution_code: str,
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    conn = (
        db.query(Connector)
        .filter(Connector.user_id == user.id, Connector.institution_code == institution_code)
        .first()
    )
    if not conn:
        raise HTTPException(status_code=404, detail="Connector not found.")
    conn.connection_status = "Not Connected"

    inst = db.query(DirectoryInstitution).filter(DirectoryInstitution.legacy_code == institution_code).first()
    if inst:
        acc = (
            db.query(UserConnectedAccount)
            .filter(UserConnectedAccount.user_id == user.id, UserConnectedAccount.institution_id == inst.institution_id)
            .first()
        )
        if acc:
            acc.authorization_status = "Disconnected"
            acc.token_reference_encrypted = None
            acc.revoked_at = datetime.now(timezone.utc)

    db.commit()
    emit_notification(
        db,
        user_id=user.id,
        category="connection",
        severity="warning",
        title=f"Account Disconnected: {conn.institution_name}",
        message=f"Connector for {conn.institution_name} was disconnected by user.",
    )
    write_audit_log(
        db,
        user_id=user.id,
        actor_email=user.email,
        action="CONNECTOR_DISCONNECTED",
        resource_type="connector",
        resource_id=institution_code,
    )
    return _serialize_connector(conn)
