# FinSphere AI – FraudShield: Complete Feature Code Reference Guide

> **Purpose of This File**  
> This single reference guide consolidates the key implementation code, exact file paths, line ranges, and clear explanatory comments for every feature built in this project—while keeping all actual **Backend (Python / FastAPI)** and **Frontend (React / TypeScript / CSS)** source files untouched so the application, build, and deployments remain intact.

---

## Table of Contents

1. **Part 1 — User Profile Picture Upload & Management System**
2. **Part 2 — Light Mode Design System & Theme Architecture**
3. **Part 3 — Recipient Lookup Intelligence & Fraud Incident PDF Report System**
4. **Part 4 — Security Hardening (Auth, Cryptography, Headers, CSP & Data Isolation)**
5. **Part 5 — Real-Time Clock & UTC Timezone Synchronization**
6. **Part 6 — Cinematic Circular Vault Login Animation & Phone Header Fix**

---

## Part 1 — User Profile Picture Upload & Management System

This section covers secure profile photo upload (JPG/PNG/WebP up to 5 MB), Pillow image decoding with EXIF stripping and square cropping, the navbar avatar dropdown menu, and circular crop/preview controls.

### 1A. Backend: Secure Image Validation, Sanitization & Storage
- **File:** `backend/app/services/avatar_service.py` (Lines 18–119)
- **Role:** Enforces the 5 MB upload cap, validates file extensions and MIME types, verifies image integrity with Pillow + decompression-bomb protection (`MAX_IMAGE_PIXELS = 25_000_000`), and re-encodes images cleanly without metadata.

```python
# ==============================================================================
# [PART 1A] Backend Avatar Validation & Processing
# File: backend/app/services/avatar_service.py (Lines 18-119)
# ==============================================================================

MAX_AVATAR_BYTES = 5 * 1024 * 1024  # 5 MB strict limit
MIN_DIMENSION_PX = 32
MAX_DIMENSION_PX = 8000
TARGET_AVATAR_SIZE = 400

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_PIL_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}

# Protect against decompression bombs before decoding any untrusted image
Image.MAX_IMAGE_PIXELS = 25_000_000


def build_avatar_url(user: User) -> Optional[str]:
    """Return an opaque public API URL with cache-busting version when user has an active avatar."""
    token = getattr(user, "avatar_token", None)
    if not token:
        return None
    updated_at = getattr(user, "avatar_updated_at", None)
    version = int(updated_at.timestamp()) if updated_at else 1
    return f"/api/v1/auth/avatar/{token}?v={version}"
```

### 1B. Backend: Avatar Upload / Remove / Serve Endpoints
- **File:** `backend/app/api/v1/auth.py` (Lines 850–911)
- **Role:** Exposes `POST /api/v1/auth/profile-picture`, `DELETE /api/v1/auth/profile-picture`, and `GET /api/v1/auth/avatar/{avatar_token}` with CSRF validation and per-user rate limiting.

```python
# ==============================================================================
# [PART 1B] Backend Avatar Remove & Public Fetch API Endpoints
# File: backend/app/api/v1/auth.py (Lines 869-910)
# ==============================================================================

@router.delete("/profile-picture")
def delete_profile_picture(
    request: Request,
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    client_ip = request.client.host if request.client else "127.0.0.1"
    check_rate_limit(f"avatar_delete:{user.id}", max_requests=20, window_seconds=60)

    removed = remove_user_avatar(db, user=user)
    if removed:
        write_audit_log(
            db,
            user_id=user.id,
            actor_email=user.email,
            action="PROFILE_PICTURE_REMOVED",
            resource_type="user",
            resource_id=str(user.id),
            ip_address=client_ip,
        )
    return {
        "message": "Profile picture removed." if removed else "No custom profile picture set.",
        "avatar_url": None,
        "user": _serialize_user(db, user),
    }


@router.get("/avatar/{avatar_token}")
def get_public_avatar(avatar_token: str, db: Session = Depends(get_db)):
    loaded = load_avatar_by_token(db, avatar_token)
    if not loaded:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile picture not found.")
    image_bytes, content_type = loaded
    return Response(
        content=image_bytes,
        media_type=content_type,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "public, max-age=3600",
        },
    )
```

### 1C. Frontend: Circular Avatar Fallback, Navbar Dropdown & Crop Modal
- **Files:**
  - `frontend/src/components/UserAvatar.tsx` (Lines 4–65) — Resolves avatar URLs and renders user initials as a fallback when no photo is set.
  - `frontend/src/components/NavbarProfileMenu.tsx` (Lines 21–119) — Top-right circular avatar trigger and dropdown menu.
  - `frontend/src/components/ProfilePhotoModal.tsx` (Lines 18–118) — Zoom, pan/reposition, circular preview, and remove controls.

```tsx
// ==============================================================================
// [PART 1C-1] Reusable Circular User Avatar with Fallback Initials
// File: frontend/src/components/UserAvatar.tsx (Lines 6-36)
// ==============================================================================
const SIZE_CLASSES: Record<AvatarSize, string> = {
  xs: "w-7 h-7 text-[10px]",
  sm: "w-8 h-8 text-[11px]",
  md: "w-10 h-10 text-xs",
  lg: "w-14 h-14 text-base",
  xl: "w-24 h-24 text-2xl",
};

export function resolveAvatarUrl(avatarUrl?: string | null): string | null {
  if (!avatarUrl || !avatarUrl.trim()) return null;
  if (/^https?:\/\//i.test(avatarUrl) || avatarUrl.startsWith("data:") || avatarUrl.startsWith("blob:")) {
    return avatarUrl;
  }
  return `${API_BASE}${avatarUrl.startsWith("/") ? "" : "/"}${avatarUrl}`;
}

export function computeInitials(fullName?: string | null, email?: string | null): string {
  const cleanName = (fullName || "").trim();
  if (cleanName) {
    const parts = cleanName.split(/\s+/).filter(Boolean);
    if (parts.length >= 2) {
      return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
    }
    return cleanName.slice(0, 2).toUpperCase();
  }
  const cleanEmail = (email || "").trim();
  if (cleanEmail) {
    return cleanEmail.slice(0, 2).toUpperCase();
  }
  return "FS";
}
```

```tsx
// ==============================================================================
// [PART 1C-2] Profile Photo Crop & Pan Constants / Clamp Logic
// File: frontend/src/components/ProfilePhotoModal.tsx (Lines 18-23, 82-117)
// ==============================================================================
const MAX_BYTES = 5 * 1024 * 1024; // 5 MB
const ALLOWED_MIME_TYPES = new Set(["image/jpeg", "image/jpg", "image/png", "image/webp"]);
const ALLOWED_EXT_RE = /\.(jpe?g|png|webp)$/i;
const STAGE_SIZE = 240;
const OUTPUT_SIZE = 400;

const getGeometry = useCallback(
  (z: number, size: { w: number; h: number } | null) => {
    if (!size || size.w <= 0 || size.h <= 0) {
      return { dispW: STAGE_SIZE, dispH: STAGE_SIZE, maxPanX: 0, maxPanY: 0 };
    }
    const baseScale = STAGE_SIZE / Math.min(size.w, size.h);
    const dispW = size.w * baseScale * z;
    const dispH = size.h * baseScale * z;
    const maxPanX = Math.max(0, (dispW - STAGE_SIZE) / 2);
    const maxPanY = Math.max(0, (dispH - STAGE_SIZE) / 2);
    return { dispW, dispH, maxPanX, maxPanY };
  },
  []
);
```

---

## Part 2 — Light Mode Design System & Theme Architecture

Centralized CSS design tokens and `ThemeProvider` power consistent Dark Mode and Light Mode styling across every page and component.

- **Files:**
  - `frontend/src/context/ThemeContext.tsx` (Lines 14–56) — Persists `fs_theme` in `localStorage` and synchronizes `<html data-theme="light">`.
  - `frontend/src/index.css` (Lines 5–42) — Core Dark Mode and Light Mode CSS variables.

```tsx
// ==============================================================================
// [PART 2A] Theme Persistence & HTML Attribute Sync
// File: frontend/src/context/ThemeContext.tsx (Lines 24-42)
// ==============================================================================
export const ThemeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [theme, setThemeState] = useState<ThemeMode>(resolveInitialTheme);

  useEffect(() => {
    const root = document.documentElement;
    root.dataset.theme = theme;
    root.classList.toggle("light", theme === "light");
    root.classList.toggle("dark", theme === "dark");
    root.style.colorScheme = theme;
    try {
      localStorage.setItem("fs_theme", theme);
    } catch {
      // Ignore storage access errors
    }
  }, [theme]);

  const setTheme = (mode: ThemeMode) => setThemeState(mode);
  const toggleTheme = () => setThemeState((prev) => (prev === "dark" ? "light" : "dark"));
```

```css
/* ==============================================================================
   [PART 2B] Centralized Dark & Light Mode Design Tokens
   File: frontend/src/index.css (Lines 5-33)
   ============================================================================== */
:root {
  --fs-bg-main: #060913;
  --fs-bg-secondary: #0d1322;
  --fs-bg-card: #0d1322;
  --fs-bg-inset: #080d1a;
  --fs-text-primary: #f1f5f9;
  --fs-text-secondary: #94a3b8;
  --fs-text-muted: #64748b;
  --fs-brand-primary: #7c3aed;
  --fs-border: #1d2842;
  --fs-bg-input: #080d1a;
  --fs-bg-hover: #141c30;
  --fs-focus-ring: #a78bfa;
}

html[data-theme="light"] {
  --fs-bg-main: #F5F7FB;
  --fs-bg-secondary: #FFFFFF;
  --fs-bg-card: #FFFFFF;
  --fs-bg-inset: #EEF2F8;
  --fs-text-primary: #172033;
  --fs-text-secondary: #526078;
  --fs-text-muted: #68758A;
  --fs-brand-primary: #5145CD;
  --fs-border: #E2E7F0;
  --fs-bg-input: #FFFFFF;
  --fs-bg-hover: #EEF1FA;
  --fs-focus-ring: #776BEB;
}
```

---

## Part 3 — Recipient Lookup Intelligence & Fraud Incident PDF Report System

This module verifies recipient phone, bank, and MFS identifiers, displays risk classification, and generates multi-page tamper-evident PDF Fraud Incident Evidence Reports.

- **Files:**
  - `backend/app/api/v1/recipient_intel.py` (Lines 30–65) — Bangladeshi phone normalization, operator mapping, and recipient risk scoring.
  - `backend/app/services/report_pdf_service.py` (Lines 29–85) — Multi-page `FPDF` generator, SHA-256 tamper-evident manifest builder, and formal legal disclaimer.
  - `backend/app/api/v1/reports.py` (Lines 29–73) — `/api/v1/reports` API schemas and serialization.
  - `frontend/src/components/RecipientLookupSection.tsx` (Lines 1–90) — Recipient Lookup search interface and PDF download workflow.

```python
# ==============================================================================
# [PART 3A] Backend Bangladeshi Phone Prefix Normalization
# File: backend/app/api/v1/recipient_intel.py (Lines 31-60)
# ==============================================================================
BD_OPERATOR_MAP = {
    "017": "Grameenphone",
    "013": "Grameenphone",
    "018": "Robi",
    "019": "Banglalink",
    "014": "Banglalink",
    "016": "Airtel (Robi)",
    "015": "Teletalk",
}

def _normalize_bd_phone(raw: str) -> Dict[str, Any]:
    cleaned = re.sub(r"[\s\-\(\)]", "", (raw or "").strip())
    if cleaned.startswith("+880"):
        local = "0" + cleaned[4:]
    elif cleaned.startswith("880"):
        local = "0" + cleaned[3:]
    else:
        local = cleaned

    is_valid = bool(re.match(r"^01[3-9]\d{8}$", local))
    prefix = local[:3] if len(local) >= 3 else ""
    operator = BD_OPERATOR_MAP.get(prefix, "Unknown Operator")
    return {
        "raw": raw.strip(),
        "normalized_local": local,
        "international": f"+88{local}" if is_valid else raw.strip(),
        "is_valid": is_valid,
        "operator": operator if is_valid else "Not Available (Invalid BD Prefix)",
    }
```

```python
# ==============================================================================
# [PART 3B] Formal Multi-Page Fraud Incident PDF Builder Header & Latin-1 Sanitizer
# File: backend/app/services/report_pdf_service.py (Lines 40-85)
# ==============================================================================
def _utc_str(dt: Optional[datetime]) -> str:
    if dt is None:
        return "Not Available"
    aware = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return aware.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

def _pdf_safe(val: Any) -> str:
    """Normalize text cleanly for Helvetica PDF core fonts without dropping readable info."""
    if val is None:
        return "Not Available"
    txt = str(val).strip()
    if not txt:
        return "Not Available"
    replacements = {
        "\u2014": "-", "\u2013": "-", "\u2192": "->", "\u2022": "*",
        "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u00a0": " ",
    }
    for k, v in replacements.items():
        txt = txt.replace(k, v)
    return txt.encode("latin-1", errors="replace").decode("latin-1")

class _FraudIncidentPDF(FPDF):
    def __init__(self, *, report_id: str, incident_ref: str, generated_utc: str):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.report_id = report_id
        self.incident_ref = incident_ref
        self.generated_utc = generated_utc
        self.set_auto_page_break(auto=True, margin=20)
        self.alias_nb_pages()

    def header(self):
        # Top Formal Banner (Dark Navy + Red Accent Stripe)
        self.set_fill_color(17, 24, 39)
        self.rect(0, 0, 210, 26, style="F")
        self.set_fill_color(220, 38, 38)
        self.rect(0, 26, 210, 1.2, style="F")
```

---

## Part 4 — Security Hardening (OWASP, Auth, Cryptography, Headers & Data Isolation)

Applies OWASP Argon2id password hashing, Fernet encryption at rest, HTTP security headers (CSP, `X-Frame-Options`, `nosniff`, HSTS), MCP transport Bearer authentication, and strict user-level data isolation.

- **Files:**
  - `backend/app/core/security.py` (Lines 18–88) — OWASP Argon2id hashing, Fernet MFA TOTP secret encryption, and TOTP verification.
  - `backend/app/main.py` (Lines 102–155) — Strict CSP policy, MCP transport auth enforcement, HSTS, and redacted error logging.
  - `backend/app/api/v1/users.py` (Lines 42–49) — Strict user isolation (non-admin accounts can only query their own record).

```python
# ==============================================================================
# [PART 4A] Argon2id Password Hashing & Fernet Encryption at Rest
# File: backend/app/core/security.py (Lines 19-69)
# ==============================================================================
_ph = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)

def hash_password(plain_password: str) -> str:
    """Hash a password using Argon2id."""
    return _ph.hash(plain_password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its Argon2id hash."""
    try:
        return _ph.verify(hashed_password, plain_password)
    except (VerifyMismatchError, VerificationError):
        return False

def encrypt_sensitive(value: str) -> str:
    """Encrypt sensitive fields at rest (e.g., MFA TOTP secrets)."""
    if not value:
        return ""
    return _get_fernet().encrypt(value.encode("utf-8")).decode("utf-8")
```

```python
# ==============================================================================
# [PART 4B] HTTP Security Headers, CSP & MCP Transport Auth Middleware
# File: backend/app/main.py (Lines 102-146)
# ==============================================================================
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
    response.headers["X-Process-Time-Ms"] = str(round((time.perf_counter() - t0) * 1000, 2))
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
```

---

## Part 5 — Real-Time Clock & UTC Timezone Synchronization

Fixes clock drift between SQLite and the browser using a backend `UTCDateTime` `TypeDecorator`, live IP IANA timezone resolution, UTC-safe frontend parsing (`parseServerDate`), and the live top-bar `LiveClockBadge`.

- **Files:**
  - `backend/app/models/models.py` (Lines 20–48) — `UTCDateTime` SQLAlchemy column TypeDecorator.
  - `backend/app/api/v1/dashboard.py` (Lines 36–55) — Live IP IANA timezone clock formatting.
  - `frontend/src/utils/dateTime.ts` (Lines 7–41) — Safely parses naive ISO timestamps as UTC (`Z`) and formats in browser local time.
  - `frontend/src/App.tsx` (Lines 22–38) — Live top-bar clock widget (`LiveClockBadge`).

```python
# ==============================================================================
# [PART 5A] Timezone-Aware UTC DateTime SQLAlchemy Column Type
# File: backend/app/models/models.py (Lines 20-40)
# ==============================================================================
class UTCDateTime(TypeDecorator):
    """Normalize DateTime columns to timezone-aware UTC across SQLite and PostgreSQL."""

    impl = _SADateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, str):
            return value
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def process_result_value(self, value, dialect):
        if value is None or isinstance(value, str):
            return value
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
```

```typescript
// ==============================================================================
// [PART 5B] Frontend UTC-Safe Date Parser & Real-Time Formatting
// File: frontend/src/utils/dateTime.ts (Lines 7-41)
// ==============================================================================
const HAS_TZ_RE = /(?:Z|[+-]\d{2}:?\d{2})$/i;
const NAIVE_ISO_RE = /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?$/;

export function parseServerDate(value: string | Date | null | undefined): Date | null {
  if (!value) return null;
  if (value instanceof Date) {
    return Number.isNaN(value.getTime()) ? null : value;
  }
  const trimmed = String(value).trim();
  if (!trimmed) return null;

  let normalized = trimmed;
  if (NAIVE_ISO_RE.test(trimmed) && !HAS_TZ_RE.test(trimmed)) {
    normalized = `${trimmed.replace(" ", "T")}Z`;
  }
  const dt = new Date(normalized);
  return Number.isNaN(dt.getTime()) ? null : dt;
}
```

---

## Part 6 — Cinematic Circular Vault Login Animation & Phone Header Fix

Implements the ~2-second circular security vault opening animation on successful login—zooming directly into the live Dashboard—along with responsive truncation fixes so the `"FraudShield"` header text stays unclipped at `390px` phone width.

- **Files:**
  - `frontend/src/components/CircularVaultTransition.tsx` (Lines 105–185, 202–265) — 4-phase `requestAnimationFrame` portal mask, concentric SVG rings, iris arms, and FraudShield hub.
  - `frontend/src/index.css` (Lines 1117–1365) — GPU `@keyframes` (`fs-vault-ring-cw`, `fs-vault-dial-ccw`, `fs-vault-arc-sweep`, `fs-vault-iris-retract`, `fs-vault-core-hub`, `fs-vault-beacon`, `fs-vault-branding`) with `transform-box: view-box`.
  - `frontend/src/App.tsx` (Lines 131–136) — Mounts strictly when `justLoggedIn` is true (never on failed logins or page refresh).
  - `frontend/src/components/Sidebar.tsx` (Lines 248–272) — Phone Mode top header truncation and spacing fix.

```tsx
// ==============================================================================
// [PART 6A] 4-Phase Circular Portal Opening & Zoom Controller
// File: frontend/src/components/CircularVaultTransition.tsx (Lines 120-185)
// ==============================================================================
const tick = (now: number) => {
  const elapsed = now - start;
  const progress = clamp01(elapsed / TOTAL_DURATION_MS);

  // 0 - 400ms   : Vault Appearance
  // 400 - 1000ms: Mechanical Rotation & Iris Prime (CSS GPU keyframes)
  // 1000 - 1550ms: Aperture Expansion & Camera Zoom through Center
  // 1550 - 2000ms: Dashboard Reveal & Smooth Dissolve
  const pAppear = easeOutCubic(elapsed / 360);
  const pFadeIn = easeOutCubic(elapsed / 160);
  const pOpen = easeInCubic((elapsed - 940) / 720);
  const pHoleBlend = easeInOutCubic((elapsed - 920) / 420);
  const pChamberOpen = 1 - easeOutCubic((elapsed - 920) / 240);
  const pFadeOut = elapsed <= 1500 ? 1 : 1 - easeOutCubic((elapsed - 1500) / 480);

  const vw = window.innerWidth || 1280;
  const vh = window.innerHeight || 720;
  const baseDiam = Math.min(400, Math.max(245, 0.56 * Math.min(vw, vh)));
  const baseRadius = baseDiam / 2;
  const baseScale = 0.84 + pAppear * 0.16;
  const zoomScale = pOpen > 0 ? baseScale + pOpen * 6.6 : baseScale;

  // Transparent circular portal hole tracks inner vault bezel cleanly
  const innerRimPx = 0.53 * baseRadius * zoomScale;
  const maxViewportRadius = Math.hypot(vw, vh) * 0.72;
  const portalRadiusPx =
    pHoleBlend > 0
      ? Math.min(maxViewportRadius * 1.15, pHoleBlend * innerRimPx)
      : 0;

  if (backdropRef.current) {
    backdropRef.current.style.opacity = String(clamp01(pFadeIn * pFadeOut));
    backdropRef.current.style.setProperty("--fs-vault-hole", `${portalRadiusPx.toFixed(1)}px`);
  }
  if (chamberPlateRef.current) {
    chamberPlateRef.current.style.opacity = String(clamp01(pChamberOpen));
  }
  if (vaultStageRef.current) {
    vaultStageRef.current.style.opacity = String(clamp01(pAppear * pFadeOut));
    vaultStageRef.current.style.transform = `scale(${zoomScale.toFixed(4)})`;
  }
  if (progress < 1) {
    rafId = window.requestAnimationFrame(tick);
  } else {
    finish();
  }
};
```

```tsx
// ==============================================================================
// [PART 6B] Phone Mode Header Overflow / Clipping Fix
// File: frontend/src/components/Sidebar.tsx (Lines 249-271)
// ==============================================================================
<div className="h-12 px-2.5 sm:px-3 flex items-center justify-between gap-1.5">
  <div className="flex items-center gap-1.5 min-w-0 flex-1 overflow-hidden">
    <button
      type="button"
      onClick={() => setMobileOpen(true)}
      aria-label="Open Navigation Menu"
      className="p-1.5 rounded-lg bg-[#1b1635] text-slate-200 hover:text-white shrink-0"
    >
      <Menu className="w-4 h-4 sm:w-5 sm:h-5" />
    </button>
    <div className="flex items-center gap-1.5 min-w-0 flex-1">
      <div className="w-6 h-6 sm:w-7 sm:h-7 rounded-md bg-[#2e2259] border border-[#5b43b8]/40 flex items-center justify-center shrink-0">
        <Cpu className="w-3.5 h-3.5 sm:w-4 sm:h-4 text-[#a78bfa]" />
      </div>
      <span className="text-[13px] sm:text-sm font-bold text-white truncate">FraudShield</span>
    </div>
  </div>
  <div className="flex items-center gap-1 sm:gap-1.5 shrink-0">
    <ThemeToggleButton />
    <LanguageSelector compact />
    <NotificationCenter />
    <NavbarProfileMenu compact />
  </div>
</div>
```

---

> **Note:** None of the actual application source files were modified—the FastAPI server, React frontend, and Vite/Vercel builds continue operating normally. Any future features can be appended as **Part 7** in this guide.
