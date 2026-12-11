import asyncio
from contextlib import asynccontextmanager
import logging
import secrets
import time

from fastapi import Depends, FastAPI, Request, WebSocket, WebSocketDisconnect, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.v1 import (
    assistant,
    auth,
    connectors,
    consents,
    dashboard,
    devices,
    intelligence,
    notifications,
    policies,
    recipient_intel,
    reports,
    services,
    sessions,
    storage,
    transactions,
    users,
)
from app.core.config import get_settings
from app.core.knowledge_base import KNOWLEDGE_BASE_ENTRIES
from app.core.security_logging import get_security_logger, redact_sensitive_text
from app.mcp_server import handle_mcp_websocket_message, mcp, verify_mcp_bearer_token
from app.db.database import (
    Base,
    SessionLocal,
    engine,
    ensure_schema_compatibility,
    get_database_info,
    get_db,
)
from app.db.seed import seed_initial_data
from app.models.models import ServiceHealth
from app.services.transaction_lifecycle import enforce_expired_critical_transactions
from app.services.vector_store import ensure_knowledge_vectors_indexed

settings = get_settings()
_sec_logger = get_security_logger("fraudshield.http")
_startup_logger = logging.getLogger("fraudshield.startup")


async def _critical_auto_reject_loop():
    """Server-side background scheduler enforcing 5-second automatic rejection deadlines."""
    while True:
        try:
            db = SessionLocal()
            try:
                enforce_expired_critical_transactions(db)
            finally:
                db.close()
        except Exception:
            pass
        await asyncio.sleep(1)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.validate_production_readiness()
    db_info = get_database_info()
    if db_info.get("ephemeral"):
        if settings.is_production and not settings.ALLOW_EPHEMERAL_SQLITE:
            raise RuntimeError(
                "PERSISTENCE ERROR: production is using a temporary SQLite database. "
                "Configure DATABASE_URL (managed PostgreSQL) or DATA_DIR on a persistent disk."
            )
        _startup_logger.critical(
            "Database storage is EPHEMERAL (backend=%s). Accounts will disappear after a "
            "restart or redeploy. Configure DATABASE_URL or DATA_DIR before going live.",
            db_info.get("backend"),
        )
    else:
        _startup_logger.info(
            "Database ready (backend=%s, persistent=%s, path=%s)",
            db_info.get("backend"),
            db_info.get("persistent"),
            db_info.get("sqlite_path", "managed"),
        )
    Base.metadata.create_all(bind=engine)
    ensure_schema_compatibility()
    db = SessionLocal()
    try:
        seed_initial_data(db)
        ensure_knowledge_vectors_indexed(db, KNOWLEDGE_BASE_ENTRIES)
    finally:
        db.close()
    worker = asyncio.create_task(_critical_auto_reject_loop())
    try:
        yield
    finally:
        worker.cancel()
        try:
            await worker
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Enterprise-grade AI-powered financial fraud detection & security platform.",
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=settings.tunnel_origin_regex,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
)


_CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self' https://maps.googleapis.com; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com data:; "
    "img-src 'self' data: blob: https:; "
    "connect-src 'self' https://maps.googleapis.com wss: ws:; "
    "frame-ancestors 'none'; "
    "object-src 'none'; "
    "base-uri 'self'"
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    corr_id = f"req-{secrets.token_hex(6)}"
    request.state.correlation_id = corr_id

    # Require authenticated JWT/MCP token on /mcp and /sse HTTP transports
    if request.url.path.startswith(("/mcp", "/sse")):
        auth_hdr = request.headers.get("authorization", "")
        bearer = auth_hdr.split(" ", 1)[1].strip() if auth_hdr.lower().startswith("bearer ") else None
        cookie_tok = request.cookies.get("fs_access_token")
        if not verify_mcp_bearer_token(bearer or cookie_tok):
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"detail": "MCP authentication required.", "correlation_id": corr_id},
                headers={"X-Correlation-ID": corr_id},
            )

    t0 = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    response.headers["X-Process-Time-Ms"] = str(elapsed_ms)
    response.headers["X-Correlation-ID"] = corr_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = _CSP_POLICY
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["Cache-Control"] = "no-store"
    if settings.is_production or request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


@app.exception_handler(Exception)
async def safe_error_handler(request: Request, exc: Exception):
    # Log redacted diagnostics server-side with correlation ID; never leak internals to clients
    corr_id = getattr(request.state, "correlation_id", None) or f"err-{secrets.token_hex(6)}"
    _sec_logger.error(
        "Unhandled server exception [%s] on %s %s: %s",
        corr_id,
        request.method,
        request.url.path,
        redact_sensitive_text(f"{type(exc).__name__}: {exc}"),
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected internal error occurred.", "correlation_id": corr_id},
        headers={"X-Correlation-ID": corr_id},
    )


@app.get("/health")
@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": settings.APP_NAME, "version": "1.0.0"}


@app.get("/health/database")
def database_health_check(db: Session = Depends(get_db)):
    info = get_database_info(public=True)
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected", **info}
    except Exception:
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "database": "unavailable", **info},
        )


@app.get("/api/system/status")
def system_status(db: Session = Depends(get_db)):
    db_ok = True
    services_summary = []
    try:
        db.execute(text("SELECT 1"))
        services = db.query(ServiceHealth).order_by(ServiceHealth.id.asc()).all()
        services_summary = [
            {"name": s.service_name, "display_name": s.display_name, "status": s.status, "latency_ms": s.latency_ms}
            for s in services
        ]
    except Exception:
        db_ok = False

    return {
        "backend_status": "online",
        "database_connectivity": "connected" if db_ok else "unavailable",
        "api_version": "1.0.0",
        "services": [] if settings.is_production else services_summary,
    }


API_PREFIX = "/api/v1"
app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(assistant.router, prefix=API_PREFIX)
app.include_router(dashboard.router, prefix=API_PREFIX)
app.include_router(users.router, prefix=API_PREFIX)
app.include_router(devices.router, prefix=API_PREFIX)
app.include_router(connectors.router, prefix=API_PREFIX)
app.include_router(transactions.router, prefix=API_PREFIX)
app.include_router(services.router, prefix=API_PREFIX)
app.include_router(policies.router, prefix=API_PREFIX)
app.include_router(sessions.router, prefix=API_PREFIX)
app.include_router(intelligence.router, prefix=API_PREFIX)
app.include_router(recipient_intel.router, prefix=API_PREFIX)
app.include_router(reports.router, prefix=API_PREFIX)
app.include_router(notifications.router, prefix=API_PREFIX)
app.include_router(consents.router, prefix=API_PREFIX)
app.include_router(storage.router, prefix=API_PREFIX)


@app.websocket("/ws/mcp")
async def mcp_websocket_endpoint(websocket: WebSocket):
    """Authenticated WebSocket transport for FinSphere-FraudShield-MCP (JSON-RPC 2.0)."""
    auth_hdr = websocket.headers.get("authorization", "")
    bearer = auth_hdr.split(" ", 1)[1].strip() if auth_hdr.lower().startswith("bearer ") else None
    cookie_tok = websocket.cookies.get("fs_access_token")
    if not verify_mcp_bearer_token(bearer or cookie_tok):
        await websocket.close(code=1008, reason="Authentication required")
        return

    await websocket.accept()
    try:
        while True:
            raw = await websocket.receive_text()
            if len(raw) > 65536:
                await websocket.send_text('{"jsonrpc":"2.0","id":null,"error":{"code":-32600,"message":"Payload too large"}}')
                continue
            reply = handle_mcp_websocket_message(raw)
            if reply is not None:
                await websocket.send_text(reply)
    except WebSocketDisconnect:
        pass


# Mount Streamable HTTP (/mcp) and legacy SSE (/sse) MCP transports
app.mount("/mcp", mcp.streamable_http_app())
app.mount("/sse", mcp.sse_app())
