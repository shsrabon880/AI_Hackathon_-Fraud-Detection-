import asyncio
from contextlib import asynccontextmanager
import time

from fastapi import Depends, FastAPI, Request, WebSocket, WebSocketDisconnect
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
from app.mcp_server import handle_mcp_websocket_message, mcp
from app.db.database import Base, SessionLocal, engine, ensure_sqlite_schema, get_db
from app.db.seed import seed_initial_data
from app.models.models import ServiceHealth
from app.services.transaction_lifecycle import enforce_expired_critical_transactions
from app.services.vector_store import ensure_knowledge_vectors_indexed

settings = get_settings()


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
    Base.metadata.create_all(bind=engine)
    ensure_sqlite_schema()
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


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    t0 = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    response.headers["X-Process-Time-Ms"] = str(elapsed_ms)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(Exception)
async def safe_error_handler(_request: Request, _exc: Exception):
    # Never leak stack traces or DB internals to clients
    return JSONResponse(status_code=500, content={"detail": "An unexpected internal error occurred."})


@app.get("/health")
@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": settings.APP_NAME, "version": "1.0.0"}


@app.get("/health/database")
def database_health_check(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception:
        return JSONResponse(status_code=503, content={"status": "degraded", "database": "unavailable"})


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
        "environment": settings.ENVIRONMENT,
        "services": services_summary,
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
    """WebSocket transport for FinSphere-FraudShield-MCP (JSON-RPC 2.0)."""
    await websocket.accept()
    try:
        while True:
            raw = await websocket.receive_text()
            reply = handle_mcp_websocket_message(raw)
            if reply is not None:
                await websocket.send_text(reply)
    except WebSocketDisconnect:
        pass


# Mount Streamable HTTP (/mcp) and legacy SSE (/sse) MCP transports
app.mount("/mcp", mcp.streamable_http_app())
app.mount("/sse", mcp.sse_app())
