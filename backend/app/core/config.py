from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded securely from environment variables."""

    APP_NAME: str = "FinSphere AI - FraudShield"
    ENVIRONMENT: str = "development"
    DATABASE_URL: str = "sqlite:///./fraudshield.db"
    # Optional directory on a mounted persistent disk (for example /var/data on
    # Render). When a relative SQLite path is used on a hosted/ephemeral
    # filesystem, the database is placed here instead of the ephemeral CWD.
    DATA_DIR: str = ""
    # Escape hatch for throw-away demo deployments. Production should always
    # use PostgreSQL or a persistent disk; leaving this false prevents a silent
    # return to ephemeral SQLite (which loses user accounts on restart).
    ALLOW_EPHEMERAL_SQLITE: bool = False
    SECRET_KEY: str = "dev-secret-change-in-production-min-32-chars"
    ENCRYPTION_KEY: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    GOOGLE_MAPS_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.0-flash"
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    OLLAMA_ENABLED: bool = True
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    OLLAMA_MODEL: str = "qwen2.5:3b"
    OLLAMA_TIMEOUT_SECONDS: float = 12.0
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"

    # Real email delivery for Sign-Up OTP verification
    BREVO_API_KEY: str = ""
    RESEND_API_KEY: str = ""
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""
    SMTP_USE_TLS: bool = True
    EMAIL_OTP_EXPIRE_SECONDS: int = 300
    EMAIL_OTP_RESEND_COOLDOWN_SECONDS: int = 60
    EMAIL_OTP_MAX_ATTEMPTS: int = 5

    # Security defaults
    MAX_UPLOAD_SIZE_BYTES: int = 5 * 1024 * 1024  # 5 MB max statement upload
    DEFAULT_RATE_LIMIT_PER_MIN: int = 120
    LOGIN_RATE_LIMIT_PER_MIN: int = 5
    PASSWORD_RESET_RATE_LIMIT_PER_HOUR: int = 3
    SEED_DEMO_DATA: bool = True
    DEMO_ADMIN_PASSWORD: str = ""
    DEMO_USER_PASSWORD: str = ""
    MCP_AUTH_TOKEN: str = ""

    # Workflow Automation Webhooks (n8n, Zapier, Make)
    N8N_WEBHOOK_URL: str = ""
    ZAPIER_WEBHOOK_URL: str = ""
    MAKE_WEBHOOK_URL: str = ""
    WORKFLOW_AUTOMATION_ENABLED: bool = True
    WORKFLOW_WEBHOOK_TIMEOUT_SECONDS: float = 3.0

    # Storage Targets (Cache/KV, NoSQL, Vector DB, Object Storage, Graph DB)
    REDIS_URL: str = ""
    MONGODB_URI: str = ""
    MONGODB_DB_NAME: str = "finsphere_fraudshield"
    PINECONE_API_KEY: str = ""
    PINECONE_INDEX_HOST: str = ""
    S3_ENDPOINT_URL: str = ""
    S3_BUCKET: str = ""
    S3_REGION: str = "auto"
    S3_ACCESS_KEY_ID: str = ""
    S3_SECRET_ACCESS_KEY: str = ""
    LOCAL_OBJECT_STORAGE_DIR: str = "data/object_storage"
    LOCAL_NOSQL_DIR: str = "data/nosql_docs"
    NEO4J_URI: str = ""
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: str = ""
    NEO4J_DATABASE: str = "neo4j"
    ALLOW_TUNNEL_ORIGINS: bool = False

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.strip().lower() == "production"

    @property
    def cors_origins(self) -> List[str]:
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",") if origin.strip()]

    @property
    def tunnel_origin_regex(self) -> str | None:
        if self.is_production or not self.ALLOW_TUNNEL_ORIGINS:
            return None
        return r"^https://.*\.(pinggy\.link|pinggy\.io|serveo\.net|serveousercontent\.com|loca\.lt|trycloudflare\.com|ngrok-free\.app)$"

    def validate_production_readiness(self) -> None:
        """Fail fast at startup if production runs with unsafe/missing secrets or CORS wildcards."""
        if not self.is_production:
            return
        weak_secrets = {
            "",
            "dev-secret-change-in-production-min-32-chars",
            "replace-with-64-char-random-secret-key",
        }
        secret = (self.SECRET_KEY or "").strip()
        if secret in weak_secrets or len(secret) < 32:
            raise RuntimeError("SECURITY ERROR: Production requires a strong SECRET_KEY (>= 32 random chars).")
        if not (self.DATABASE_URL or "").strip():
            raise RuntimeError("SECURITY ERROR: DATABASE_URL must be configured in production.")
        if "*" in self.cors_origins:
            raise RuntimeError("SECURITY ERROR: Wildcard CORS origin ('*') is forbidden in production.")


@lru_cache
def get_settings() -> Settings:
    return Settings()
