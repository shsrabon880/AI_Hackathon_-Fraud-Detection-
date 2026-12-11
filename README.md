# FinSphere AI – FraudShield

> **Security Notice — Git History & Secret Rotation:**
> If any API keys, database credentials, signing secrets, or default passwords were ever hardcoded or committed to git history previously, **rotate all affected secrets immediately** and purge sensitive history before deploying publicly. Never commit `.env`, `.db`, `.db-wal`, `.db-shm`, or credential files.

## Architecture
- **Frontend (`frontend/`):** React 18, TypeScript, Tailwind CSS, Vite
- **Backend (`backend/`):** FastAPI, SQLAlchemy, Pydantic v2, Argon2id, JWT + HttpOnly cookies + DB session revocation, TOTP MFA

## Account Persistence
Registered accounts persist across logout, browser restart, session expiry,
backend restart and redeploy. Production must use managed PostgreSQL via
`DATABASE_URL` (recommended) or SQLite on a mounted persistent disk via
`DATA_DIR`. Relative SQLite on an ephemeral hosted filesystem is rejected in
production unless `ALLOW_EPHEMERAL_SQLITE=true` is explicitly set. See
[`docs/DATABASE_PERSISTENCE.md`](docs/DATABASE_PERSISTENCE.md) for deployment,
backup and restore steps.

## Security Hardening Controls
1. **Secrets & Environment Validation:** All keys, database URLs, and tokens load from `.env` (`backend/.env.example`, `frontend/.env.example`). In `ENVIRONMENT=production`, startup enforces strong `SECRET_KEY` (>= 32 chars, non-default), configured `DATABASE_URL`, explicit `ALLOWED_ORIGINS` (no `*`), and disabled tunnel CORS regexes.
2. **PII & Data Minimization:** Logs and error responses use server-side correlation IDs with sensitive token/PII redaction. External LLM providers receive anonymized telemetry (`user_code` instead of emails/names, masked IPs). Account deletion (`DELETE /api/v1/auth/account`) purges user files, blobs, telemetry, and anonymizes audit logs.
3. **Production Hardening:** OpenAPI/Swagger UI (`/docs`, `/redoc`, `/openapi.json`) is disabled when `ENVIRONMENT=production`. All HTTP responses include `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Strict-Transport-Security`, `Content-Security-Policy`, `Referrer-Policy`, and `Permissions-Policy`.
4. **Authentication & Complex Logic:** Strict per-IP rate limiting on login (`5/min`) and password reset (`3/hour`), CSRF double-submit verification, DB-backed JWT session revocation (`logout`, password change, password reset), role-based access control, CSV formula-injection neutralization, AST-only arithmetic evaluation (zero `eval()`), and authenticated MCP transports.
