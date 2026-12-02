from datetime import datetime, timezone
import json
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, verify_csrf_if_cookie_auth, write_audit_log
from app.db.database import Base, engine, get_db
from app.models.models import (
    Connector,
    ConsentAuditEvent,
    Device,
    NotificationPreference,
    SecurityPolicy,
    Transaction,
    User,
    UserConsent,
)
from app.schemas.schemas import ConsentPermissionsUpdateRequest, ConsentSubmitRequest

router = APIRouter(prefix="/consents", tags=["User Agreement & Permissions"])

CURRENT_AGREEMENT_VERSION = "1.0.0"
CURRENT_POLICY_VERSION = "2026.11"
_consent_tables_ensured = False


def _ensure_consent_tables() -> None:
    global _consent_tables_ensured
    if _consent_tables_ensured:
        return
    try:
        Base.metadata.create_all(bind=engine)
        _consent_tables_ensured = True
    except Exception:
        pass


def get_or_init_user_consent(db: Session, user: User) -> UserConsent:
    _ensure_consent_tables()
    consent = db.query(UserConsent).filter(UserConsent.user_id == user.id).first()
    if not consent:
        consent = UserConsent(
            user_id=user.id,
            agreement_version=CURRENT_AGREEMENT_VERSION,
            policy_version=CURRENT_POLICY_VERSION,
            mandatory_terms_accepted=False,
            privacy_policy_acknowledged=False,
            data_processing_understood=False,
            bank_mfs_connection_allowed=False,
            notification_access_allowed=False,
            device_security_monitoring_allowed=False,
            location_access_allowed=False,
            transaction_analysis_allowed=False,
            selected_language=getattr(user, "preferred_language", "en") or "en",
            status="pending",
        )
        db.add(consent)
        db.commit()
        db.refresh(consent)
    return consent


def is_agreement_required_for_user(db: Session, user: User) -> bool:
    _ensure_consent_tables()
    try:
        consent = db.query(UserConsent).filter(UserConsent.user_id == user.id).first()
    except Exception:
        return False

    if consent and consent.status == "accepted" and (
        consent.mandatory_terms_accepted
        and consent.privacy_policy_acknowledged
        and consent.data_processing_understood
    ):
        return False

    # Show Terms & Conditions only on the user's first login (session_count <= 1).
    # On 2nd or subsequent logins, never show the agreement gate again.
    try:
        from app.models.models import UserSession
        session_count = db.query(UserSession).filter(UserSession.user_id == user.id).count()
        if session_count >= 2:
            return False
    except Exception:
        pass

    return True


def _serialize_consent(consent: UserConsent) -> dict:
    agreement_required = (
        consent.status != "accepted"
        or not (
            consent.mandatory_terms_accepted
            and consent.privacy_policy_acknowledged
            and consent.data_processing_understood
        )
        or consent.agreement_version != CURRENT_AGREEMENT_VERSION
    )
    return {
        "user_id": consent.user_id,
        "agreement_version": consent.agreement_version,
        "current_agreement_version": CURRENT_AGREEMENT_VERSION,
        "policy_version": consent.policy_version,
        "current_policy_version": CURRENT_POLICY_VERSION,
        "version_update_required": consent.status == "accepted"
        and consent.agreement_version != CURRENT_AGREEMENT_VERSION,
        "agreement_required": agreement_required,
        "mandatory_terms_accepted": consent.mandatory_terms_accepted,
        "privacy_policy_acknowledged": consent.privacy_policy_acknowledged,
        "data_processing_understood": consent.data_processing_understood,
        "permissions": {
            "bank_mfs_connection_allowed": consent.bank_mfs_connection_allowed,
            "notification_access_allowed": consent.notification_access_allowed,
            "device_security_monitoring_allowed": consent.device_security_monitoring_allowed,
            "location_access_allowed": consent.location_access_allowed,
            "transaction_analysis_allowed": consent.transaction_analysis_allowed,
        },
        "selected_language": consent.selected_language,
        "status": consent.status,
        "accepted_at": consent.accepted_at.isoformat() if consent.accepted_at else None,
        "updated_at": consent.updated_at.isoformat() if consent.updated_at else None,
    }


def _record_consent_event(
    db: Session,
    user: User,
    consent: UserConsent,
    event_type: str,
    notes: str | None = None,
) -> ConsentAuditEvent:
    snapshot = {
        "mandatory_terms_accepted": consent.mandatory_terms_accepted,
        "privacy_policy_acknowledged": consent.privacy_policy_acknowledged,
        "data_processing_understood": consent.data_processing_understood,
        "bank_mfs_connection_allowed": consent.bank_mfs_connection_allowed,
        "notification_access_allowed": consent.notification_access_allowed,
        "device_security_monitoring_allowed": consent.device_security_monitoring_allowed,
        "location_access_allowed": consent.location_access_allowed,
        "transaction_analysis_allowed": consent.transaction_analysis_allowed,
    }
    evt = ConsentAuditEvent(
        user_id=user.id,
        event_type=event_type,
        agreement_version=consent.agreement_version,
        policy_version=consent.policy_version,
        selected_language=consent.selected_language,
        status=consent.status,
        permissions_snapshot_json=json.dumps(snapshot),
        notes=notes,
    )
    db.add(evt)
    return evt


@router.get("/me")
def get_my_consent(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    consent = get_or_init_user_consent(db, current_user)
    return _serialize_consent(consent)


@router.post("/accept")
def accept_agreement_and_permissions(
    payload: ConsentSubmitRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    _csrf: None = Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    if not (
        payload.mandatory_terms_accepted
        and payload.privacy_policy_acknowledged
        and payload.data_processing_understood
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="All mandatory agreements (Terms & Conditions, Privacy Policy, and Data Processing Policy) must be accepted to continue.",
        )

    consent = get_or_init_user_consent(db, current_user)
    now = datetime.now(timezone.utc)
    was_renewed = (
        consent.status == "accepted" and consent.agreement_version != CURRENT_AGREEMENT_VERSION
    )

    consent.agreement_version = CURRENT_AGREEMENT_VERSION
    consent.policy_version = CURRENT_POLICY_VERSION
    consent.mandatory_terms_accepted = True
    consent.privacy_policy_acknowledged = True
    consent.data_processing_understood = True
    consent.bank_mfs_connection_allowed = bool(payload.bank_mfs_connection_allowed)
    consent.notification_access_allowed = bool(payload.notification_access_allowed)
    consent.device_security_monitoring_allowed = bool(payload.device_security_monitoring_allowed)
    consent.location_access_allowed = bool(payload.location_access_allowed)
    consent.transaction_analysis_allowed = bool(payload.transaction_analysis_allowed)
    consent.selected_language = payload.selected_language or current_user.preferred_language or "en"
    consent.status = "accepted"
    consent.accepted_at = now
    consent.updated_at = now

    # Sync language preference if user changed it on the agreement screen
    if payload.selected_language and current_user.preferred_language != payload.selected_language:
        current_user.preferred_language = payload.selected_language

    # Sync notification preferences if notification permission was explicitly toggled
    notif_pref = (
        db.query(NotificationPreference)
        .filter(NotificationPreference.user_id == current_user.id)
        .first()
    )
    if notif_pref and not consent.notification_access_allowed:
        notif_pref.fraud_alerts = False
        notif_pref.new_device_login = False
        notif_pref.account_connections = False
        notif_pref.suspicious_login = False
        notif_pref.tx_review = False

    event_type = "VERSION_RENEWED" if was_renewed else "ACCEPTED"
    _record_consent_event(
        db,
        current_user,
        consent,
        event_type=event_type,
        notes=f"Mandatory terms accepted (v{CURRENT_AGREEMENT_VERSION}) in language '{consent.selected_language}'.",
    )

    write_audit_log(
        db=db,
        actor_email=current_user.email,
        action="USER_AGREEMENT_ACCEPTED",
        resource_type="user_consent",
        resource_id=str(consent.id),
        user_id=current_user.id,
        ip_address=request.client.host if request.client else "127.0.0.1",
        details={
            "agreement_version": consent.agreement_version,
            "policy_version": consent.policy_version,
            "language": consent.selected_language,
            "bank_mfs_connection_allowed": consent.bank_mfs_connection_allowed,
            "notification_access_allowed": consent.notification_access_allowed,
            "device_security_monitoring_allowed": consent.device_security_monitoring_allowed,
            "location_access_allowed": consent.location_access_allowed,
            "transaction_analysis_allowed": consent.transaction_analysis_allowed,
        },
    )

    db.commit()
    db.refresh(consent)
    return _serialize_consent(consent)


@router.post("/decline")
def decline_mandatory_agreement(
    request: Request,
    current_user: User = Depends(get_current_user),
    _csrf: None = Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    consent = get_or_init_user_consent(db, current_user)
    consent.mandatory_terms_accepted = False
    consent.privacy_policy_acknowledged = False
    consent.data_processing_understood = False
    consent.status = "declined"
    consent.updated_at = datetime.now(timezone.utc)

    _record_consent_event(
        db,
        current_user,
        consent,
        event_type="DECLINED",
        notes="User declined mandatory Terms & Conditions and logged out.",
    )
    write_audit_log(
        db=db,
        actor_email=current_user.email,
        action="USER_AGREEMENT_DECLINED",
        resource_type="user_consent",
        resource_id=str(consent.id),
        user_id=current_user.id,
        ip_address=request.client.host if request.client else "127.0.0.1",
        details={"agreement_version": consent.agreement_version},
    )
    db.commit()
    return {"declined": True, "status": "declined"}


@router.put("/permissions")
def update_optional_permissions(
    payload: ConsentPermissionsUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    _csrf: None = Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    consent = get_or_init_user_consent(db, current_user)
    changed_fields: list[str] = []
    withdrawn_fields: list[str] = []

    for field in [
        "bank_mfs_connection_allowed",
        "notification_access_allowed",
        "device_security_monitoring_allowed",
        "location_access_allowed",
        "transaction_analysis_allowed",
    ]:
        val = getattr(payload, field)
        if val is not None and getattr(consent, field) != bool(val):
            setattr(consent, field, bool(val))
            changed_fields.append(f"{field}={bool(val)}")
            if not bool(val):
                withdrawn_fields.append(field)

    if payload.selected_language:
        consent.selected_language = payload.selected_language

    # Enforce withdrawal side-effects where technically applicable
    if "bank_mfs_connection_allowed" in withdrawn_fields:
        # Disconnect active optional connectors if user withdraws bank/MFS connection consent
        active_conns = (
            db.query(Connector)
            .filter(Connector.user_id == current_user.id, Connector.connection_status == "Connected")
            .all()
        )
        for conn in active_conns:
            conn.connection_status = "Not Connected"

    if "notification_access_allowed" in withdrawn_fields:
        notif_pref = (
            db.query(NotificationPreference)
            .filter(NotificationPreference.user_id == current_user.id)
            .first()
        )
        if notif_pref:
            notif_pref.fraud_alerts = False
            notif_pref.new_device_login = False
            notif_pref.account_connections = False
            notif_pref.suspicious_login = False
            notif_pref.tx_review = False

    consent.updated_at = datetime.now(timezone.utc)
    evt_type = "PERMISSION_WITHDRAWN" if withdrawn_fields else "PERMISSION_UPDATED"
    note_summary = payload.notes or (
        f"Updated permissions: {', '.join(changed_fields)}" if changed_fields else "Permissions reviewed."
    )
    _record_consent_event(db, current_user, consent, event_type=evt_type, notes=note_summary)

    write_audit_log(
        db=db,
        actor_email=current_user.email,
        action=f"CONSENT_{evt_type}",
        resource_type="user_consent",
        resource_id=str(consent.id),
        user_id=current_user.id,
        ip_address=request.client.host if request.client else "127.0.0.1",
        details={"changes": changed_fields, "withdrawn": withdrawn_fields},
    )
    db.commit()
    db.refresh(consent)
    return _serialize_consent(consent)


@router.post("/withdraw-all")
def withdraw_all_optional_permissions(
    request: Request,
    current_user: User = Depends(get_current_user),
    _csrf: None = Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    consent = get_or_init_user_consent(db, current_user)
    consent.bank_mfs_connection_allowed = False
    consent.notification_access_allowed = False
    consent.device_security_monitoring_allowed = False
    consent.location_access_allowed = False
    consent.transaction_analysis_allowed = False
    consent.updated_at = datetime.now(timezone.utc)

    # Disconnect optional bank/MFS connectors
    active_conns = (
        db.query(Connector)
        .filter(Connector.user_id == current_user.id, Connector.connection_status == "Connected")
        .all()
    )
    for conn in active_conns:
        conn.connection_status = "Not Connected"

    _record_consent_event(
        db,
        current_user,
        consent,
        event_type="PERMISSION_WITHDRAWN",
        notes="User withdrew all optional permissions; mandatory platform terms remain active.",
    )
    write_audit_log(
        db=db,
        actor_email=current_user.email,
        action="CONSENT_ALL_OPTIONAL_WITHDRAWN",
        resource_type="user_consent",
        resource_id=str(consent.id),
        user_id=current_user.id,
        ip_address=request.client.host if request.client else "127.0.0.1",
        details={"all_optional_withdrawn": True},
    )
    db.commit()
    db.refresh(consent)
    return _serialize_consent(consent)


@router.get("/history")
def list_my_consent_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    events = (
        db.query(ConsentAuditEvent)
        .filter(ConsentAuditEvent.user_id == current_user.id)
        .order_by(ConsentAuditEvent.created_at.desc(), ConsentAuditEvent.id.desc())
        .limit(50)
        .all()
    )
    result = []
    for e in events:
        try:
            snap = json.loads(e.permissions_snapshot_json or "{}")
        except Exception:
            snap = {}
        result.append(
            {
                "id": e.id,
                "event_type": e.event_type,
                "agreement_version": e.agreement_version,
                "policy_version": e.policy_version,
                "selected_language": e.selected_language,
                "status": e.status,
                "permissions_snapshot": snap,
                "notes": e.notes,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
        )
    return result


@router.get("/export-data")
def export_my_personal_data(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    consent = get_or_init_user_consent(db, current_user)
    events = (
        db.query(ConsentAuditEvent)
        .filter(ConsentAuditEvent.user_id == current_user.id)
        .order_by(ConsentAuditEvent.created_at.desc())
        .limit(100)
        .all()
    )
    connectors = db.query(Connector).filter(Connector.user_id == current_user.id).all()
    devices = db.query(Device).filter(Device.user_id == current_user.id).all()
    transactions = (
        db.query(Transaction)
        .filter(Transaction.user_id == current_user.id)
        .order_by(Transaction.tx_timestamp.desc())
        .limit(100)
        .all()
    )
    policy = db.query(SecurityPolicy).filter(SecurityPolicy.user_id == current_user.id).first()

    _record_consent_event(
        db,
        current_user,
        consent,
        event_type="DATA_EXPORT",
        notes="User exported personal data & consent audit bundle (JSON).",
    )
    write_audit_log(
        db=db,
        actor_email=current_user.email,
        action="USER_PERSONAL_DATA_EXPORTED",
        resource_type="user",
        resource_id=str(current_user.id),
        user_id=current_user.id,
        ip_address=request.client.host if request.client else "127.0.0.1",
        details={"exported_by": current_user.email},
    )
    db.commit()

    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "platform": "FinSphere AI – FraudShield",
        "user_profile": {
            "id": current_user.id,
            "user_code": current_user.user_code,
            "full_name": current_user.full_name,
            "email": current_user.email,
            "phone_number": current_user.phone_number,
            "country": current_user.country,
            "preferred_language": current_user.preferred_language,
            "role": current_user.role,
            "created_at": current_user.created_at.isoformat() if current_user.created_at else None,
        },
        "consent_record": _serialize_consent(consent),
        "consent_audit_trail": [
            {
                "event_type": e.event_type,
                "agreement_version": e.agreement_version,
                "policy_version": e.policy_version,
                "selected_language": e.selected_language,
                "status": e.status,
                "notes": e.notes,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in events
        ],
        "connected_institutions": [
            {
                "institution_code": c.institution_code,
                "institution_name": c.institution_name,
                "category": c.category,
                "connection_status": c.connection_status,
                "masked_account": c.masked_account,
                "is_sandbox": c.is_sandbox,
            }
            for c in connectors
        ],
        "registered_devices": [
            {
                "device_name": d.device_name,
                "os": d.os,
                "browser": d.browser,
                "trust_status": d.trust_status,
                "last_active_at": d.last_active_at.isoformat() if d.last_active_at else None,
            }
            for d in devices
        ],
        "security_policy": {
            "mfa_required": policy.mfa_required if policy else False,
            "high_risk_threshold": policy.high_risk_threshold if policy else 70,
            "session_timeout_minutes": policy.session_timeout_minutes if policy else 30,
        },
        "recent_transactions_count": len(transactions),
    }
