"""End-to-end persistence verification for FinSphere AI - FraudShield.

Runs two separate Python processes against the same SQLite file to prove that
registered accounts survive a real backend restart. This script is intentionally
standalone so it does not depend on pytest import order.

Usage (from the backend directory):

    .venv\\Scripts\\python.exe scripts\\verify_persistence.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

PHASE = os.environ.get("FS_PERSIST_PHASE", "seed")
DB_PATH = Path(os.environ.get("FS_PERSIST_DB", BACKEND_ROOT / "persistence_check.db"))
CREDS_PATH = Path(os.environ.get("FS_PERSIST_CREDS", BACKEND_ROOT / "persistence_check.json"))

os.environ["DATABASE_URL"] = f"sqlite:///{DB_PATH.as_posix()}"
os.environ["ENVIRONMENT"] = "development"
os.environ["SEED_DEMO_DATA"] = "false"

from fastapi.testclient import TestClient  # noqa: E402

from app.api.v1 import auth as auth_router  # noqa: E402
from app.db.database import Base, engine, ensure_schema_compatibility  # noqa: E402
from app.main import app  # noqa: E402
from app.services import cache_store  # noqa: E402

PASSWORD = "StrongPass#2026"
RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    RESULTS.append((name, bool(condition), detail))
    print(f"{'PASS' if condition else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))


def reset_rate_limits() -> None:
    with cache_store._LOCK:
        cache_store._RATE_BUCKETS.clear()


def register_and_verify(client: TestClient, email: str, full_name: str) -> tuple[int, dict]:
    capture: dict[str, str] = {}

    def fake_email(recipient: str, name: str, otp: str) -> None:
        capture["otp"] = otp

    auth_router.send_signup_otp_email = fake_email
    reset_rate_limits()
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": PASSWORD,
            "confirm_password": PASSWORD,
        },
    )
    check(f"register {email}", reg.status_code == 201, reg.text[:180])
    payload = reg.json()
    check("OTP delivered during signup", payload.get("otp_sent") is True)
    check("signup requires email verification", payload.get("verification_required") is True)

    otp = capture.get("otp", "")
    reset_rate_limits()
    verified = client.post("/api/v1/auth/verify-signup-otp", json={"email": email, "otp": otp})
    check(f"verify OTP {email}", verified.status_code == 200, verified.text[:180])
    return int(payload["user"]["id"]), payload


def login(client: TestClient, email: str) -> dict:
    reset_rate_limits()
    res = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    check(f"login {email}", res.status_code == 200, res.text[:180])
    return res.json()


def phase_seed() -> int:
    if DB_PATH.exists():
        DB_PATH.unlink()
    for suffix in ("-wal", "-shm"):
        extra = Path(str(DB_PATH) + suffix)
        if extra.exists():
            extra.unlink()

    Base.metadata.create_all(bind=engine)
    ensure_schema_compatibility()

    email_one = "persist.one@finsphere.ai"
    email_two = "persist.two@finsphere.ai"

    with TestClient(app) as client:
        user_one_id, _ = register_and_verify(client, email_one, "Persist One")

        # Duplicate registration with different casing must be rejected and the
        # existing account must not be overwritten.
        reset_rate_limits()
        dup = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Attacker",
                "email": email_one.upper(),
                "password": "OtherPass#2026",
                "confirm_password": "OtherPass#2026",
            },
        )
        check(
            "duplicate email rejected (case-insensitive)",
            dup.status_code == 409 and "already registered" in dup.json().get("detail", ""),
            dup.text[:180],
        )

        first_login = login(client, email_one)
        check("same account id on login", int(first_login["user"]["id"]) == user_one_id)
        token = first_login["access_token"]

        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        check("authenticated /me works", me.status_code == 200 and me.json()["email"] == email_one)

        # Logout must revoke only the session, never the account.
        out = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
        check("logout succeeds", out.status_code == 200, out.text[:120])
        login_after_logout = login(client, email_one)
        check(
            "login after logout uses same account",
            int(login_after_logout["user"]["id"]) == user_one_id,
        )

        # Simulated session expiry: an invalid/expired token is rejected, but the
        # account still exists and can log in again.
        expired = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer expired.token.value"})
        check("expired token rejected", expired.status_code == 401)
        login_after_expiry = login(client, email_one)
        check(
            "login after session expiry uses same account",
            int(login_after_expiry["user"]["id"]) == user_one_id,
        )

        # Simulated browser restart: drop browser cookies and log in again with
        # only the registered email + password.
        client.cookies.clear()
        browser_login = login(client, email_one)
        check(
            "login after browser restart uses same account",
            int(browser_login["user"]["id"]) == user_one_id,
        )

        # Second user + isolation checks.
        user_two_id, _ = register_and_verify(client, email_two, "Persist Two")
        second_login = login(client, email_two)
        second_token = second_login["access_token"]
        check("second account has a different id", user_two_id != user_one_id)
        second_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {second_token}"})
        check(
            "user sees only their own profile",
            second_me.status_code == 200 and second_me.json()["email"] == email_two,
        )
        users_api = client.get("/api/v1/users", headers={"Authorization": f"Bearer {second_token}"})
        users_body = users_api.json()
        check(
            "non-admin sees only their own user record",
            users_api.status_code == 200
            and users_body.get("is_admin_view") is False
            and len(users_body.get("items", [])) == 1
            and users_body["items"][0]["email"] == email_two,
            users_api.text[:180],
        )
        escalate = client.patch(
            f"/api/v1/users/{user_one_id}",
            headers={"Authorization": f"Bearer {second_token}"},
            json={"role": "admin"},
        )
        check("non-admin cannot change another user's role", escalate.status_code == 403)

        # Email provider outage during signup must not delete the account.
        email_three = "persist.three@finsphere.ai"

        def failing_email(recipient: str, name: str, otp: str) -> None:
            raise auth_router.EmailDeliveryError("simulated email provider outage")

        auth_router.send_signup_otp_email = failing_email
        reset_rate_limits()
        outage = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Persist Three",
                "email": email_three,
                "password": PASSWORD,
                "confirm_password": PASSWORD,
            },
        )
        check(
            "registration succeeds even when OTP email fails",
            outage.status_code == 201 and outage.json().get("otp_sent") is False,
            outage.text[:180],
        )
        reset_rate_limits()
        pending_login = client.post(
            "/api/v1/auth/login", json={"email": email_three, "password": PASSWORD}
        )
        check(
            "account survives OTP delivery failure (403 unverified, not 401 unknown)",
            pending_login.status_code == 403 and "not verified" in pending_login.text.lower(),
            pending_login.text[:180],
        )
        reset_rate_limits()
        pending_dup = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Duplicate Pending",
                "email": email_three,
                "password": PASSWORD,
                "confirm_password": PASSWORD,
            },
        )
        check(
            "pending account still blocks duplicate registration",
            pending_dup.status_code == 409,
            pending_dup.text[:180],
        )

        health = client.get("/health/database")
        db_info = health.json()
        check("database health endpoint reports persistence", db_info.get("ephemeral") is False, str(db_info))

    CREDS_PATH.write_text(
        json.dumps(
            {
                "email_one": email_one,
                "email_two": email_two,
                "email_three": email_three,
                "user_one_id": user_one_id,
                "user_two_id": user_two_id,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\nStarting a second Python process to simulate a backend restart...")
    env = dict(os.environ)
    env["FS_PERSIST_PHASE"] = "verify"
    completed = subprocess.run(
        [sys.executable, str(Path(__file__).resolve())],
        cwd=str(BACKEND_ROOT),
        env=env,
        text=True,
        capture_output=True,
        timeout=300,
    )
    print(completed.stdout)
    if completed.stderr.strip():
        print(completed.stderr, file=sys.stderr)

    all_ok = all(ok for _, ok, _ in RESULTS) and completed.returncode == 0
    print(f"\nPHASE 1 RESULT: {'ALL PASS' if all_ok else 'FAILURES PRESENT'}")
    if all_ok:
        engine.dispose()
        for path in (
            DB_PATH,
            CREDS_PATH,
            Path(str(DB_PATH) + "-wal"),
            Path(str(DB_PATH) + "-shm"),
        ):
            try:
                path.unlink()
            except FileNotFoundError:
                pass
    return 0 if all_ok else 1


def phase_verify() -> int:
    creds = json.loads(CREDS_PATH.read_text(encoding="utf-8"))
    email_one = creds["email_one"]
    email_two = creds["email_two"]
    email_three = creds["email_three"]
    user_one_id = int(creds["user_one_id"])
    user_two_id = int(creds["user_two_id"])

    with TestClient(app) as client:
        restored = login(client, email_one)
        check(
            "account still exists after backend restart",
            int(restored["user"]["id"]) == user_one_id,
            restored["user"]["email"],
        )
        token = restored["access_token"]
        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        check(
            "profile restored after backend restart",
            me.status_code == 200 and me.json()["email"] == email_one,
        )

        second = login(client, email_two)
        check(
            "second account still exists after backend restart",
            int(second["user"]["id"]) == user_two_id,
        )

        reset_rate_limits()
        pending = client.post(
            "/api/v1/auth/login", json={"email": email_three, "password": PASSWORD}
        )
        check(
            "OTP-outage account still exists after backend restart",
            pending.status_code == 403 and "not verified" in pending.text.lower(),
            pending.text[:180],
        )

        reset_rate_limits()
        dup = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Duplicate",
                "email": email_one,
                "password": PASSWORD,
                "confirm_password": PASSWORD,
            },
        )
        check(
            "duplicate still rejected after restart",
            dup.status_code == 409 and "already registered" in dup.json().get("detail", ""),
        )

        health = client.get("/health/database").json()
        check("database still healthy after restart", health.get("status") == "ok", str(health))

    print(f"\nPHASE 2 RESULT: {'ALL PASS' if all(ok for _, ok, _ in RESULTS) else 'FAILURES PRESENT'}")
    return 0 if all(ok for _, ok, _ in RESULTS) else 1


if __name__ == "__main__":
    try:
        code = phase_seed() if PHASE == "seed" else phase_verify()
    finally:
        if PHASE == "seed":
            try:
                engine.dispose()
            except Exception:
                pass
    sys.exit(code)
