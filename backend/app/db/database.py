import logging
import os
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import declarative_base, sessionmaker

from app.core.config import get_settings

logger = logging.getLogger("fraudshield.database")

settings = get_settings()


def _normalise_database_url(raw_url: str) -> str:
    """Normalise legacy Heroku/Render PostgreSQL URLs for SQLAlchemy + psycopg 3."""
    db_url = (raw_url or "").strip()
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql+psycopg://", 1)
    elif db_url.startswith("postgresql://") and "+psycopg" not in db_url:
        db_url = db_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return db_url


def _looks_like_hosted_ephemeral_host() -> bool:
    """True for Render-style ephemeral containers even when ENVIRONMENT is not production."""
    return bool(os.environ.get("RENDER") or os.environ.get("RENDER_SERVICE_ID"))


def _persistent_data_dir() -> Path | None:
    """Return a writable persistent data directory, if one is configured/mounted."""
    configured = (settings.DATA_DIR or "").strip()
    if configured:
        candidate = Path(configured).expanduser()
        try:
            candidate.mkdir(parents=True, exist_ok=True)
        except OSError:
            logger.warning("Configured DATA_DIR is not writable: %s", configured)
            return None
        return candidate.resolve()

    # Render persistent disks are commonly mounted at /var/data. The directory
    # only exists when a disk is actually attached, so this is a safe probe.
    render_disk = Path("/var/data")
    if render_disk.exists() and render_disk.is_dir():
        return render_disk.resolve()
    return None


def _resolve_sqlite_url(db_url: str) -> tuple[str, Path | None, bool]:
    """Resolve a SQLite URL and report whether it points at ephemeral storage.

    Relative SQLite files are fine for local development, but on Render (or in
    production) they live on the ephemeral container filesystem and are wiped on
    every restart/redeploy. When DATA_DIR or /var/data exists we transparently
    move the file there. In production we refuse to start on ephemeral SQLite
    unless ALLOW_EPHEMERAL_SQLITE is explicitly enabled.
    """
    prefix = "sqlite:///"
    if not db_url.startswith(prefix):
        return db_url, None, False

    raw_path = db_url[len(prefix):]
    query = ""
    if "?" in raw_path:
        raw_path, query = raw_path.split("?", 1)
        query = "?" + query

    if raw_path in ("", ":memory:") or raw_path.startswith("file::memory:"):
        return db_url, None, True

    hosted = settings.is_production or _looks_like_hosted_ephemeral_host()
    data_dir = _persistent_data_dir() if hosted else None
    path = Path(raw_path).expanduser()

    if not path.is_absolute() and hosted and data_dir is not None:
        path = data_dir / path.name
        logger.info("Redirecting SQLite database to persistent disk: %s", path)

    resolved = path.resolve()

    if hosted:
        if data_dir is not None and (resolved == data_dir or data_dir in resolved.parents):
            ephemeral = False
        else:
            ephemeral = True
    else:
        ephemeral = False

    if ephemeral and settings.is_production and not settings.ALLOW_EPHEMERAL_SQLITE:
        raise RuntimeError(
            "PERSISTENCE ERROR: SQLite is configured on an ephemeral filesystem at "
            f"'{resolved}'. User accounts would be lost on every restart/redeploy. "
            "Set DATABASE_URL to a managed PostgreSQL database (recommended) or set "
            "DATA_DIR to a mounted persistent disk. For a throw-away demo you may set "
            "ALLOW_EPHEMERAL_SQLITE=true temporarily."
        )
    if ephemeral:
        logger.critical(
            "SQLite database '%s' is on EPHEMERAL storage. User accounts will be lost "
            "when this service restarts or redeploys. Set DATABASE_URL (PostgreSQL) or "
            "DATA_DIR to a persistent disk.",
            resolved,
        )

    return f"sqlite:///{resolved.as_posix()}{query}", resolved, ephemeral


db_url, sqlite_path, sqlite_ephemeral = _resolve_sqlite_url(
    _normalise_database_url(settings.DATABASE_URL)
)

is_sqlite = db_url.startswith("sqlite")
engine_kwargs = {"pool_pre_ping": True}

if is_sqlite:
    engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    engine_kwargs["pool_size"] = 10
    engine_kwargs["max_overflow"] = 20
    engine_kwargs["pool_recycle"] = 1800
    if (
        settings.is_production
        and "postgres" in db_url.lower()
        and "sslmode=" not in db_url.lower()
        and "localhost" not in db_url.lower()
        and "127.0.0.1" not in db_url
    ):
        engine_kwargs["connect_args"] = {"sslmode": "require"}

engine = create_engine(db_url, **engine_kwargs)

# Enable SQLite foreign keys and WAL mode for safer concurrent reads/writes
if is_sqlite:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

_DB_INFO = {
    "backend": "sqlite" if is_sqlite else engine.dialect.name,
    "persistent": not sqlite_ephemeral,
    "ephemeral": sqlite_ephemeral,
    "environment": settings.ENVIRONMENT,
    "hosted": settings.is_production or _looks_like_hosted_ephemeral_host(),
}
if is_sqlite:
    _DB_INFO["sqlite_path"] = str(sqlite_path) if sqlite_path else ":memory:"


def get_database_info(public: bool = False) -> dict:
    """Safe database metadata for logs/health checks (never includes credentials)."""
    info = dict(_DB_INFO)
    if public and info.get("ephemeral"):
        info["warning"] = (
            "Database is on ephemeral storage. Accounts and user data will be lost "
            "when the service restarts or redeploys."
        )
    if public and settings.is_production and info.get("sqlite_path"):
        info["sqlite_path"] = Path(info["sqlite_path"]).name
    return info


def get_db():
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _execute_ddl(statement: str, description: str) -> bool:
    """Run one idempotent DDL statement in its own transaction.

    PostgreSQL aborts the whole transaction after an error (for example when an
    index cannot be created because legacy duplicate rows exist), so isolating
    each statement keeps a single failed migration from skipping the rest.
    """
    try:
        with engine.begin() as conn:
            conn.execute(text(statement))
        return True
    except Exception as exc:  # pragma: no cover - depends on legacy DB contents
        logger.warning("Schema step '%s' skipped: %s", description, exc)
        return False


def _ensure_case_insensitive_email_uniqueness() -> None:
    """Normalise legacy emails and enforce a DB-level case-insensitive unique index."""
    if engine.dialect.name not in ("sqlite", "postgresql"):
        return
    # Different casing must not be able to create a second account.
    _execute_ddl(
        "UPDATE users SET email = LOWER(TRIM(email)) WHERE email <> LOWER(TRIM(email))",
        "normalise legacy user emails",
    )
    _execute_ddl(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email_lower ON users (LOWER(email))",
        "case-insensitive unique email index",
    )


def _ensure_sqlite_columns() -> None:
    with engine.begin() as conn:
        user_cols = [row[1] for row in conn.execute(text("PRAGMA table_info(users)")).fetchall()]
        if user_cols:
            if "email_verified" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN email_verified BOOLEAN NOT NULL DEFAULT 1"))
            if "phone_number" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN phone_number VARCHAR(32)"))
            if "country" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN country VARCHAR(80) NOT NULL DEFAULT 'Bangladesh'"))
            if "preferred_language" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN preferred_language VARCHAR(12) NOT NULL DEFAULT 'en'"))
            if "avatar_token" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN avatar_token VARCHAR(96)"))
                conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_avatar_token ON users(avatar_token)"))
            if "avatar_object_key" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN avatar_object_key VARCHAR(255)"))
            if "avatar_mime" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN avatar_mime VARCHAR(64)"))
            if "avatar_updated_at" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN avatar_updated_at DATETIME"))

        tx_cols = [row[1] for row in conn.execute(text("PRAGMA table_info(transactions)")).fetchall()]
        if tx_cols:
            if "auto_reject_deadline" not in tx_cols:
                conn.execute(text("ALTER TABLE transactions ADD COLUMN auto_reject_deadline DATETIME"))
            if "auto_rejected_at" not in tx_cols:
                conn.execute(text("ALTER TABLE transactions ADD COLUMN auto_rejected_at DATETIME"))

        notif_cols = [row[1] for row in conn.execute(text("PRAGMA table_info(notifications)")).fetchall()]
        if notif_cols:
            if "transaction_id" not in notif_cols:
                conn.execute(text("ALTER TABLE notifications ADD COLUMN transaction_id INTEGER"))
            if "tx_ref" not in notif_cols:
                conn.execute(text("ALTER TABLE notifications ADD COLUMN tx_ref VARCHAR(80)"))
            if "event_type" not in notif_cols:
                conn.execute(text("ALTER TABLE notifications ADD COLUMN event_type VARCHAR(48) NOT NULL DEFAULT 'system'"))
            if "risk_score" not in notif_cols:
                conn.execute(text("ALTER TABLE notifications ADD COLUMN risk_score FLOAT"))
            if "risk_category" not in notif_cols:
                conn.execute(text("ALTER TABLE notifications ADD COLUMN risk_category VARCHAR(48)"))
            if "transaction_amount" not in notif_cols:
                conn.execute(text("ALTER TABLE notifications ADD COLUMN transaction_amount FLOAT"))
            if "currency" not in notif_cols:
                conn.execute(text("ALTER TABLE notifications ADD COLUMN currency VARCHAR(12) DEFAULT 'BDT'"))
            if "transaction_status" not in notif_cols:
                conn.execute(text("ALTER TABLE notifications ADD COLUMN transaction_status VARCHAR(48)"))
            if "dedupe_key" not in notif_cols:
                conn.execute(text("ALTER TABLE notifications ADD COLUMN dedupe_key VARCHAR(128)"))
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS idx_notifications_dedupe_key ON notifications(dedupe_key)"))


def _ensure_postgres_columns() -> None:
    """Idempotent additive migrations for existing PostgreSQL databases.

    These mirror the SQLite upgrades. They only add columns/indexes; no table is
    ever dropped, truncated or recreated.
    """
    statements = [
        ("users", "email_verified", "BOOLEAN NOT NULL DEFAULT TRUE"),
        ("users", "phone_number", "VARCHAR(32)"),
        ("users", "country", "VARCHAR(80) NOT NULL DEFAULT 'Bangladesh'"),
        ("users", "preferred_language", "VARCHAR(12) NOT NULL DEFAULT 'en'"),
        ("users", "avatar_token", "VARCHAR(96)"),
        ("users", "avatar_object_key", "VARCHAR(255)"),
        ("users", "avatar_mime", "VARCHAR(64)"),
        ("users", "avatar_updated_at", "TIMESTAMP WITH TIME ZONE"),
        ("transactions", "auto_reject_deadline", "TIMESTAMP WITH TIME ZONE"),
        ("transactions", "auto_rejected_at", "TIMESTAMP WITH TIME ZONE"),
        ("notifications", "transaction_id", "INTEGER"),
        ("notifications", "tx_ref", "VARCHAR(80)"),
        ("notifications", "event_type", "VARCHAR(48) NOT NULL DEFAULT 'system'"),
        ("notifications", "risk_score", "DOUBLE PRECISION"),
        ("notifications", "risk_category", "VARCHAR(48)"),
        ("notifications", "transaction_amount", "DOUBLE PRECISION"),
        ("notifications", "currency", "VARCHAR(12) DEFAULT 'BDT'"),
        ("notifications", "transaction_status", "VARCHAR(48)"),
        ("notifications", "dedupe_key", "VARCHAR(128)"),
    ]
    for table, column, ddl_type in statements:
        _execute_ddl(
            f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {ddl_type}",
            f"{table}.{column}",
        )
    _execute_ddl(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_avatar_token ON users(avatar_token)",
        "users.avatar_token index",
    )
    _execute_ddl(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_notifications_dedupe_key ON notifications(dedupe_key)",
        "notifications.dedupe_key index",
    )


def ensure_schema_compatibility() -> None:
    """Apply safe, idempotent schema upgrades for SQLite and PostgreSQL.

    This never drops tables or deletes rows. It only adds missing columns and
    indexes so upgrades preserve every existing account and record.
    """
    dialect = engine.dialect.name
    if dialect == "sqlite":
        _ensure_sqlite_columns()
    elif dialect == "postgresql":
        _ensure_postgres_columns()
    _ensure_case_insensitive_email_uniqueness()


# Backwards-compatible alias for older imports.
ensure_sqlite_schema = ensure_schema_compatibility
