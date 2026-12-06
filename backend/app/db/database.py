from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import declarative_base, sessionmaker

from app.core.config import get_settings

settings = get_settings()

db_url = settings.DATABASE_URL.strip()
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql+psycopg://", 1)
elif db_url.startswith("postgresql://") and "+psycopg" not in db_url:
    db_url = db_url.replace("postgresql://", "postgresql+psycopg://", 1)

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


def get_db():
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_sqlite_schema() -> None:
    """Safely add new columns to existing SQLite tables if upgrading an existing DB file."""
    if not is_sqlite:
        return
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
