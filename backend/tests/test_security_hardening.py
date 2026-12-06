import asyncio
import os
import sys
from pathlib import Path

import httpx
import pytest

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))
os.environ["DATABASE_URL"] = f"sqlite:///{BACKEND_ROOT / 'test_security.db'}"

from app.api.v1 import assistant as assistant_router  # noqa: E402
from app.api.v1 import auth as auth_router  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.core.email_service import _otp_html  # noqa: E402
from app.core.security_logging import redact_sensitive_text  # noqa: E402
from app.db.database import Base, SessionLocal, engine  # noqa: E402
from app.db.seed import seed_initial_data  # noqa: E402
from app.main import app  # noqa: E402
from app.mcp_server import handle_mcp_websocket_message  # noqa: E402
from app.models.models import AuditLog, Transaction, User  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def setup_security_db():
    test_db = BACKEND_ROOT / "test_security.db"
    if test_db.exists():
        test_db.unlink()
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_initial_data(db)
    finally:
        db.close()
    yield
    engine.dispose()
    if test_db.exists():
        test_db.unlink()


def _run(coro):
    return asyncio.run(coro)


def test_secret_and_production_readiness_guards():
    prod_bad = Settings(
        ENVIRONMENT="production",
        SECRET_KEY="dev-secret-change-in-production-min-32-chars",
        DATABASE_URL="sqlite:///./prod.db",
    )
    with pytest.raises(RuntimeError):
        prod_bad.validate_production_readiness()

    prod_wildcard = Settings(
        ENVIRONMENT="production",
        SECRET_KEY="A" * 48,
        ALLOWED_ORIGINS="*",
        ALLOW_TUNNEL_ORIGINS=True,
    )
    with pytest.raises(RuntimeError):
        prod_wildcard.validate_production_readiness()
    # Tunnel regex must be disabled in production even if ALLOW_TUNNEL_ORIGINS=True
    assert prod_wildcard.tunnel_origin_regex is None

    prod_ok = Settings(
        ENVIRONMENT="production",
        SECRET_KEY="Z" * 48,
        ALLOWED_ORIGINS="https://app.finsphere.ai",
    )
    prod_ok.validate_production_readiness()


def test_pii_redaction_external_llm_sanitization_and_html_escaping():
    raw = "User alice@example.com failed with Bearer eyJhbGciOiJIUzI1NiJ9.abcdefghij.klmnopqrstuv api_key=sk-1234567890abcdef"
    redacted = redact_sensitive_text(raw)
    assert "alice@example.com" not in redacted
    assert "eyJhbGciOiJIUzI1NiJ9" not in redacted
    assert "sk-1234567890abcdef" not in redacted
    assert "[REDACTED" in redacted

    ctx = {
        "user": {"email": "secret@example.com", "full_name": "Real Name", "user_code": "USR-999"},
        "latest_inspected_transaction": {"ip_address": "103.21.244.55"},
    }
    clean_ctx = assistant_router._sanitize_live_ctx_for_external_llm(ctx)
    assert "email" not in clean_ctx["user"]
    assert clean_ctx["user"]["full_name"] == "USR-999"
    assert clean_ctx["latest_inspected_transaction"]["ip_address"] == "103.21.244.xxx"

    html_out = _otp_html("Title", "Sub", "<script>alert(1)</script>", "Intro", "123456", 5)
    assert "<script>" not in html_out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_out


def test_ast_arithmetic_evaluator_blocks_code_execution_and_dos():
    assert assistant_router._safe_eval_arithmetic("12 + 8 * 2") == 28
    with pytest.raises(ValueError):
        assistant_router._safe_eval_arithmetic("9 ** 999999")
    with pytest.raises(ValueError):
        assistant_router._safe_eval_arithmetic("__import__('os').system('whoami')")


def test_security_headers_mcp_auth_and_rate_limits():
    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Security headers on /health
            h = await client.get("/health")
            assert h.status_code == 200
            assert h.headers.get("X-Content-Type-Options") == "nosniff"
            assert h.headers.get("X-Frame-Options") == "DENY"
            assert "default-src 'self'" in h.headers.get("Content-Security-Policy", "")
            assert h.headers.get("X-Correlation-ID", "").startswith("req-")

            # 2. Unauthenticated MCP endpoints must return 401
            mcp_unauth = await client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
            assert mcp_unauth.status_code == 401
            sse_unauth = await client.get("/sse")
            assert sse_unauth.status_code == 401

            # 3. Login rate limit (5 attempts per minute per IP)
            for _ in range(5):
                r = await client.post(
                    "/api/v1/auth/login",
                    json={"email": "ratelimit-probe@example.com", "password": "WrongPassword!1"},
                )
                assert r.status_code == 401
            blocked = await client.post(
                "/api/v1/auth/login",
                json={"email": "ratelimit-probe@example.com", "password": "WrongPassword!1"},
            )
            assert blocked.status_code == 429

            # 4. Password reset rate limit (3 per hour per IP)
            for _ in range(3):
                fp = await client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"})
                assert fp.status_code == 200
            fp_blocked = await client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"})
            assert fp_blocked.status_code == 429

    _run(run())


def test_mcp_argument_validation_and_rbac_and_csv_injection_and_deletion(monkeypatch):
    # Invalid kwargs to MCP tool must return JSON-RPC -32602 rather than crashing
    bad_mcp = handle_mcp_websocket_message(
        '{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{"name":"list_supported_bd_banks","arguments":"not-a-dict"}}'
    )
    assert bad_mcp is not None and "-32602" in bad_mcp

    monkeypatch.setattr(auth_router, "send_signup_otp_email", lambda *_args, **_kw: None)

    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # Standard user vs Admin RBAC on /services/{service_name}/check
            user_login = await client.post(
                "/api/v1/auth/login",
                json={"email": "ayesha@finsphere.ai", "password": "AyeshaSafe#2026"},
            )
            assert user_login.status_code == 200
            user_headers = {"Authorization": f"Bearer {user_login.json()['access_token']}"}

            svc_forbid = await client.post("/api/v1/services/tx_monitor/check", headers=user_headers)
            assert svc_forbid.status_code == 403

            # CSV Formula injection neutralization
            tx_r = await client.post(
                "/api/v1/transactions",
                json={
                    "amount": 500,
                    "recipient_name": "=CMD|'/C calc'!A0",
                    "recipient_account": "01711001122",
                    "source_institution": "bKash",
                },
                headers=user_headers,
            )
            assert tx_r.status_code == 201
            csv_r = await client.get("/api/v1/transactions/export/csv?range=all", headers=user_headers)
            assert csv_r.status_code == 200
            assert "'=CMD|'/C calc'!A0" in csv_r.text

            # Change password revokes other active sessions
            second_login = await client.post(
                "/api/v1/auth/login",
                json={"email": "ayesha@finsphere.ai", "password": "AyeshaSafe#2026"},
            )
            assert second_login.status_code == 200
            second_headers = {"Authorization": f"Bearer {second_login.json()['access_token']}"}

            chg = await client.post(
                "/api/v1/auth/change-password",
                json={
                    "current_password": "AyeshaSafe#2026",
                    "new_password": "AyeshaNew!2026",
                    "confirm_password": "AyeshaNew!2026",
                },
                headers=second_headers,
            )
            assert chg.status_code == 200
            # Earlier token must now be revoked (401), current token still active (200)
            assert (await client.get("/api/v1/auth/me", headers=user_headers)).status_code == 401
            assert (await client.get("/api/v1/auth/me", headers=second_headers)).status_code == 200

            # Account deletion purges user & anonymizes audit log PII
            del_r = await client.request(
                "DELETE",
                "/api/v1/auth/account",
                json={"password": "AyeshaNew!2026"},
                headers=second_headers,
            )
            assert del_r.status_code == 200

            db = SessionLocal()
            try:
                assert db.query(User).filter(User.email == "ayesha@finsphere.ai").first() is None
                leaked_logs = db.query(AuditLog).filter(AuditLog.actor_email == "ayesha@finsphere.ai").count()
                assert leaked_logs == 0
            finally:
                db.close()

    _run(run())
