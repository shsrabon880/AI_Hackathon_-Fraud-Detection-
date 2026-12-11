# Account & Database Persistence Runbook

This runbook explains why registered accounts disappeared in earlier deployments,
what was changed, and how to deploy, back up and restore the database safely.

## 1. Root cause

The live backend used a relative SQLite file (`sqlite:///./fraudshield.db`) on
Render's **ephemeral container filesystem**. Every restart, redeploy or free-tier
spin-down recreated an empty container, and startup re-seeded demo users. That is
why a previously registered account could no longer log in even though the
frontend, passwords and JWT code were fine.

Session expiry, logout and browser restarts were **not** the cause: they only
remove tokens/cookies, never user rows.

## 2. Required production configuration

Use one of these two options. Managed PostgreSQL is recommended.

### Option A - Managed PostgreSQL (recommended)

Set these in Render Dashboard -> Environment (or apply `render.yaml`):

```text
ENVIRONMENT=production
DATABASE_URL=postgresql://user:password@host:5432/finsphere_fraudshield?sslmode=require
SECRET_KEY=<64+ random characters>
ENCRYPTION_KEY=<Fernet key>
ALLOWED_ORIGINS=https://aihackathon-fraud-detection-fronten.vercel.app
COOKIE_SECURE=true
COOKIE_SAMESITE=none
```

`render.yaml` now declares a managed PostgreSQL database and wires its
`connectionString` into `DATABASE_URL`. Free database plans can expire; use a
paid plan (or Neon/Supabase/RDS) for long-lived accounts.

### Option B - SQLite on a persistent disk

Attach a Render persistent disk mounted at `/var/data`, then either set
`DATA_DIR=/var/data` or point `DATABASE_URL` directly at
`sqlite:////var/data/fraudshield.db`.

Startup automatically redirects a relative SQLite path into `DATA_DIR` when it is
configured (or into `/var/data` when that disk is mounted). This keeps existing
SQLite deployments working without code changes.

### Production guard

If `ENVIRONMENT=production` and SQLite still resolves to ephemeral storage,
startup fails with a clear `PERSISTENCE ERROR` instead of silently losing
accounts. `ALLOW_EPHEMERAL_SQLITE=true` is an explicit, temporary escape hatch
for throw-away demos only.

`GET /health/database` reports:

```json
{
  "status": "ok",
  "database": "connected",
  "backend": "postgresql",
  "persistent": true,
  "ephemeral": false,
  "environment": "production",
  "hosted": true
}
```

Never expose credentials in that response; only safe metadata is returned.

## 3. Schema migrations

There is no destructive initialization in production. On startup the backend:

1. Runs `Base.metadata.create_all` (creates only missing tables).
2. Runs `ensure_schema_compatibility()` for additive, idempotent upgrades:
   - adds missing columns to `users`, `transactions`, `notifications`;
   - adds indexes for avatar tokens and notification dedupe keys;
   - normalizes legacy email casing;
   - creates `uq_users_email_lower` as `UNIQUE (LOWER(email))`.
3. Seeds demo data only when `SEED_DEMO_DATA=true`. Set it to `false` in
   production. Seeding never deletes or overwrites real accounts.

Each migration statement runs in its own transaction so one failed step does not
abort the remaining upgrades. No table is dropped or truncated.

## 4. Backups

Managed PostgreSQL:

- Enable automated daily backups/snapshots in Render, Neon or Supabase.
- Keep at least 7 daily + 4 weekly restore points for a demo, longer for real use.
- Test a restore into a staging database at least quarterly.

Manual logical backup (PostgreSQL):

```bash
pg_dump "$DATABASE_URL" --format=custom --file=finsphere_backup_$(date +%Y%m%d).dump
```

SQLite persistent-disk backup (make a consistent copy, including WAL):

```bash
sqlite3 /var/data/fraudshield.db ".backup '/var/data/backup/fraudshield-$(date +%Y%m%d).db'"
```

Store backups outside the application container (object storage or your
provider's managed backup service).

## 5. Restore

PostgreSQL:

```bash
pg_restore --clean --if-exists --no-owner --dbname "$DATABASE_URL" finsphere_backup_YYYYMMDD.dump
```

SQLite:

1. Stop the backend so no writes are in progress.
2. Replace the database file on the persistent disk with the backup copy.
3. Remove stale `-wal`/`-shm` files next to it.
4. Start the backend and check `GET /health/database`.
5. Log in with an existing account to confirm the restore.

## 6. Verification

Local two-process restart test (registers users, logs out, expires sessions,
restarts in a second Python process, then logs in again):

```powershell
cd backend
.venv\Scripts\python.exe scripts\verify_persistence.py
```

Full backend test suite:

```powershell
cd backend
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"
.venv\Scripts\python.exe -m pytest -q
```

Test suite coverage includes case-insensitive duplicate registration, OTP email
outage without account deletion, logout/session-expiry re-login, browser restart,
backend restart, per-user isolation and persistence reporting.

## 7. Important limitations

- Accounts already lost to past ephemeral restarts cannot be recovered; only
  future persistence can be guaranteed.
- Changing Render environment variables/database requires Dashboard access.
  Deploying this code alone does not move production off ephemeral SQLite.
- Demo users are re-seeded only when `SEED_DEMO_DATA=true`. Keep it `false` for a
  production service that should contain only real registered users.
