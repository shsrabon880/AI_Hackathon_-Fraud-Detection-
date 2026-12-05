from fastapi import HTTPException
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.v1.connectors import (
    complete_institution_authorization,
    disconnect_connected_account,
    initiate_institution_authorization,
    list_connected_accounts,
    list_directory_countries,
    list_directory_institutions,
    refresh_connected_account,
    update_connected_account_permissions,
)
from app.core.security import decrypt_sensitive, hash_password
from app.data.banking_directory import seed_global_banking_directory
from app.db.database import Base
from app.models.models import User, UserConnectedAccount
from app.schemas.schemas import (
    ConnectedAccountPermissionsUpdate,
    DirectoryOAuthAuthorizeRequest,
    DirectoryOAuthCallbackRequest,
)


def _make_db_with_users():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    seed_global_banking_directory(db)

    u1 = User(
        user_code="USR-DIR-1",
        full_name="Owner One",
        email="owner1@finsphere.ai",
        password_hash=hash_password("StrongPass#123"),
        role="user",
        status="active",
        email_verified=True,
    )
    u2 = User(
        user_code="USR-DIR-2",
        full_name="Owner Two",
        email="owner2@finsphere.ai",
        password_hash=hash_password("StrongPass#123"),
        role="user",
        status="active",
        email_verified=True,
    )
    db.add_all([u1, u2])
    db.commit()
    db.refresh(u1)
    db.refresh(u2)
    return db, u1, u2


def test_country_language_prioritization_and_country_search():
    db, u1, _ = _make_db_with_users()
    try:
        ar_res = list_directory_countries(lang="ar", search=None, user=u1, db=db)
        top_ar_codes = [c["country_code"] for c in ar_res["countries"][:2]]
        assert set(top_ar_codes) == {"AE", "SA"}
        assert ar_res["countries"][0]["is_language_priority"] is True

        bn_res = list_directory_countries(lang="bn", search=None, user=u1, db=db)
        top_bn_codes = [c["country_code"] for c in bn_res["countries"][:2]]
        assert "BD" in top_bn_codes

        search_sg = list_directory_countries(lang="fr", search="Singapour", user=u1, db=db)
        assert len(search_sg["countries"]) == 1
        assert search_sg["countries"][0]["country_code"] == "SG"
    finally:
        db.close()


def test_bangladesh_and_global_institution_classification_and_filters():
    db, u1, _ = _make_db_with_users()
    try:
        bd_all = list_directory_institutions(
            country_code="BD", category=None, availability="all", search=None, sort="availability", user=u1, db=db
        )
        assert bd_all["country"]["regulator_name"] == "Bangladesh Bank"
        mfs_only = list_directory_institutions(
            country_code="BD",
            category="Mobile Financial Services",
            availability="all",
            search=None,
            sort="alpha",
            user=u1,
            db=db,
        )
        mfs_ids = {i["institution_id"] for i in mfs_only["items"]}
        assert {"bd_bkash", "bd_nagad", "bd_rocket", "bd_upay"} == mfs_ids

        # Verified local official logos should be marked logo_verified=True; unavailable assets fall back to Initials
        sonali = next(i for i in bd_all["items"] if i["institution_id"] == "bd_sonali_bank")
        assert sonali["logo_verified"] is True
        assert sonali["logo_source"] == "/logos/bd_sonali_bank.png"
        assert sonali["connectable"] is False

        krishi = next(i for i in bd_all["items"] if i["institution_id"] == "bd_krishi_bank")
        assert krishi["logo_verified"] is False
        assert krishi["logo_source"] is None

        bkash = next(i for i in bd_all["items"] if i["institution_id"] == "bd_bkash")
        assert bkash["logo_verified"] is True
        assert bkash["logo_source"] == "/logos/bkash.jpg"
        assert bkash["connectable"] is True

        gb_res = list_directory_institutions(
            country_code="GB", category="Digital Banks", availability="all", search=None, sort="alpha", user=u1, db=db
        )
        monzo = next(i for i in gb_res["items"] if i["institution_id"] == "gb_monzo")
        assert monzo["logo_verified"] is True
        assert monzo["logo_source"] == "/logos/gb_monzo.svg"

        sg_res = list_directory_institutions(
            country_code="SG", category="Digital Banks", availability="all", search=None, sort="alpha", user=u1, db=db
        )
        assert {i["short_name"] for i in sg_res["items"]} == {"GXS Bank", "MariBank", "Trust Bank SG"}
    finally:
        db.close()


def test_zero_credential_oauth_isolation_and_revocation():
    db, u1, u2 = _make_db_with_users()
    try:
        # Unsupported bank must refuse authorization cleanly
        with pytest.raises(HTTPException) as exc_unsupp:
            initiate_institution_authorization(
                "bd_sonali_bank",
                DirectoryOAuthAuthorizeRequest(account_type="Savings"),
                user=u1,
                _=None,
                db=db,
            )
        assert exc_unsupp.value.status_code == 400
        assert "Direct Connection Not Available" in exc_unsupp.value.detail

        # Supported sandbox institution initiates OAuth state cleanly
        auth = initiate_institution_authorization(
            "gb_monzo",
            DirectoryOAuthAuthorizeRequest(account_type="Checking / Current", account_label="9876"),
            user=u1,
            _=None,
            db=db,
        )
        assert auth["is_sandbox"] is True
        assert auth["masked_account_reference"].endswith("9876")

        # Another user cannot steal user1's OAuth state
        with pytest.raises(HTTPException) as exc_hijack:
            complete_institution_authorization(
                "gb_monzo",
                DirectoryOAuthCallbackRequest(state=auth["state"], decision="approve"),
                user=u2,
                _=None,
                db=db,
            )
        assert exc_hijack.value.status_code == 400

        # Valid user approves consent -> encrypted token reference minted
        cb = complete_institution_authorization(
            "gb_monzo",
            DirectoryOAuthCallbackRequest(
                state=auth["state"],
                decision="approve",
                granted_permissions=["Transaction History", "Balance Metadata"],
            ),
            user=u1,
            _=None,
            db=db,
        )
        assert cb["status"] == "connected"
        acc_id = cb["account"]["id"]

        db_acc = db.query(UserConnectedAccount).filter(UserConnectedAccount.id == acc_id).first()
        assert db_acc.token_reference_encrypted is not None
        assert decrypt_sensitive(db_acc.token_reference_encrypted).startswith("fs_tok_")

        # User isolation: u2 sees 0 accounts and cannot refresh/edit/disconnect u1's account
        assert list_connected_accounts(include_disconnected=False, user=u2, db=db)["items"] == []
        with pytest.raises(HTTPException):
            refresh_connected_account(acc_id, user=u2, _=None, db=db)
        with pytest.raises(HTTPException):
            update_connected_account_permissions(
                acc_id, ConnectedAccountPermissionsUpdate(granted_permissions=["Transaction History"]), user=u2, _=None, db=db
            )
        with pytest.raises(HTTPException):
            disconnect_connected_account(acc_id, user=u2, _=None, db=db)

        # Owner can update permissions & refresh while active
        updated = update_connected_account_permissions(
            acc_id,
            ConnectedAccountPermissionsUpdate(granted_permissions=["Transaction History"]),
            user=u1,
            _=None,
            db=db,
        )
        assert updated["granted_permissions"] == ["Transaction History"]
        refreshed = refresh_connected_account(acc_id, user=u1, _=None, db=db)
        assert refreshed["token_active"] is True

        # Disconnecting revokes encrypted token reference and blocks future sync
        disc = disconnect_connected_account(acc_id, user=u1, _=None, db=db)
        assert disc["authorization_status"] == "Disconnected"
        assert disc["token_active"] is False

        with pytest.raises(HTTPException) as exc_revoked:
            refresh_connected_account(acc_id, user=u1, _=None, db=db)
        assert exc_revoked.value.status_code == 409
    finally:
        db.close()
