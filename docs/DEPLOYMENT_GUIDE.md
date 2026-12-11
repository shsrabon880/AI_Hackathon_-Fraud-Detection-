# FinSphere AI – FraudShield: Cloud Deployment & Operations Guide

## 1. Target Cloud Architecture
- **Frontend Hosting:** Vercel (`https://aihackathon-fraud-detection-fronten.vercel.app/`) with `frontend/vercel.json` rewriting `/api/(.*)` and `/health*` over HTTPS to Render.
- **Backend Hosting:** Render Managed Web Service (`https://ai-hackathon-fraud-detection.onrender.com`), running `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
- **Database:** Managed PostgreSQL (Render PostgreSQL, Neon, or Supabase) connected via `DATABASE_URL` (`postgresql+psycopg://...`).

## 2. Required Production Environment Variables (Render Dashboard)
Never commit real secrets to Git. Configure only in Render Dashboard → Environment:
- `ENVIRONMENT=production`
- `DATABASE_URL=<Managed PostgreSQL Connection URI with sslmode=require>`
- `SECRET_KEY=<64+ char random secret>`
- `ENCRYPTION_KEY=<Fernet 32-byte base64 key>`
- `ALLOWED_ORIGINS=https://aihackathon-fraud-detection-fronten.vercel.app`
- `COOKIE_SECURE=true`
- `COOKIE_SAMESITE=none` *(or `lax` when proxied through Vercel domain)*
- `RESEND_API_KEY=<Resend key>` *(or `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`)*
- `OPENAI_API_KEY=<Optional OpenAI API Key>`

## 3. Health Checks & Rollback Procedures
- **Liveness Check:** `GET /health`
- **Database Connectivity Check:** `GET /health/database` (`SELECT 1` verification)
- **System Telemetry Status:** `GET /api/system/status`
- **Rollback:** Render & Vercel retain immutable deployment snapshots; use **"Rollback to previous deploy"** in Render or **Instant Rollback** in Vercel if a release fails health verification.
- **Automated Backups:** Enable scheduled daily snapshots in Managed PostgreSQL provider (Neon/Render Postgres) and verify restore drills quarterly.

## 4. Account Persistence (required)
Registered accounts must survive restarts, redeploys and free-tier spin-downs.
**Never use a relative SQLite path on Render** - the container filesystem is
ephemeral. Use managed PostgreSQL via `DATABASE_URL` (recommended) or a SQLite
file on a mounted persistent disk via `DATA_DIR=/var/data`.

- `ENVIRONMENT=production` with ephemeral SQLite now fails fast with a clear
  `PERSISTENCE ERROR` unless `ALLOW_EPHEMERAL_SQLITE=true` is set explicitly.
- `SEED_DEMO_DATA=false` in production so only real registered users exist.
- `GET /health/database` reports backend, `persistent` and `ephemeral` flags.
- Schema upgrades are additive and idempotent; no production table is dropped.
- Email uniqueness is enforced at the DB level with `UNIQUE (LOWER(email))`.

Full deployment, backup, restore and verification instructions:
[`docs/DATABASE_PERSISTENCE.md`](./DATABASE_PERSISTENCE.md).
