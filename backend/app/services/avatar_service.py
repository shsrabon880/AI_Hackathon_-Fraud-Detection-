"""Secure profile picture validation, sanitization, and object storage management."""

from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
import re
import secrets
from typing import Optional

from fastapi import HTTPException, status
from PIL import Image, ImageOps, UnidentifiedImageError, features
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.models import AvatarStorageBlob, ObjectArtifact, User
from app.services.object_store import delete_raw_object, get_raw_object, put_raw_object

MAX_AVATAR_BYTES = 5 * 1024 * 1024  # 5 MB strict limit
MIN_DIMENSION_PX = 32
MAX_DIMENSION_PX = 8000
TARGET_AVATAR_SIZE = 400

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_PIL_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9_-]{16,96}$")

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


def validate_and_process_avatar(
    raw_bytes: bytes,
    declared_filename: Optional[str] = None,
    declared_content_type: Optional[str] = None,
) -> tuple[bytes, str, str, tuple[int, int]]:
    """
    Validate file size, extension, declared MIME type, and actual image binary via Pillow,
    then re-encode cleanly without EXIF/metadata to strip malicious payloads.
    """
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")

    if len(raw_bytes) > MAX_AVATAR_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Profile picture exceeds the 5 MB maximum upload limit.",
        )

    if declared_filename:
        ext = Path(declared_filename).suffix.lower()
        if ext and ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported file format. Please upload a JPG, PNG, or WebP image.",
            )

    if declared_content_type:
        ct_norm = declared_content_type.split(";", 1)[0].strip().lower()
        if ct_norm and ct_norm != "application/octet-stream" and ct_norm not in ALLOWED_CONTENT_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported image MIME type. Allowed types: JPG, PNG, WebP.",
            )

    try:
        with Image.open(BytesIO(raw_bytes)) as verify_img:
            detected_format = (verify_img.format or "").upper()
            if detected_format not in ALLOWED_PIL_FORMATS:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Unsupported or invalid image encoding. Allowed formats: JPG, PNG, WebP.",
                )
            width, height = verify_img.size
            if (
                width < MIN_DIMENSION_PX
                or height < MIN_DIMENSION_PX
                or width > MAX_DIMENSION_PX
                or height > MAX_DIMENSION_PX
            ):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Image dimensions must be between {MIN_DIMENSION_PX}x{MIN_DIMENSION_PX} and {MAX_DIMENSION_PX}x{MAX_DIMENSION_PX} pixels.",
                )
            verify_img.verify()
    except HTTPException:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Corrupted or unrecognized image file. Please choose a valid JPG, PNG, or WebP image.",
        )

    # Full decode, EXIF auto-orient, center square fit, and metadata-free re-encoding
    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            img.load()
            oriented = ImageOps.exif_transpose(img)
            if oriented.mode not in ("RGB", "RGBA"):
                has_alpha = "A" in oriented.getbands()
                oriented = oriented.convert("RGBA" if has_alpha else "RGB")

            # Center-crop to square and scale down cleanly if larger than TARGET_AVATAR_SIZE
            w, h = oriented.size
            min_side = min(w, h)
            left = (w - min_side) // 2
            top = (h - min_side) // 2
            squared = oriented.crop((left, top, left + min_side, top + min_side))
            target_px = min(min_side, TARGET_AVATAR_SIZE)
            if target_px != min_side:
                squared = squared.resize((target_px, target_px), Image.Resampling.LANCZOS)

            out = BytesIO()
            if features.check("webp"):
                squared.save(out, format="WEBP", quality=88, method=6)
                return out.getvalue(), "image/webp", "webp", (target_px, target_px)

            squared.save(out, format="PNG", optimize=True)
            return out.getvalue(), "image/png", "png", (target_px, target_px)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to process image safely. Please upload another JPG, PNG, or WebP file.",
        )


def _cleanup_old_avatar(
    db: Session,
    *,
    old_key: Optional[str],
    old_token: Optional[str],
) -> None:
    """Remove old stored avatar objects & metadata after replacement or deletion succeeds."""
    if old_token:
        db.query(AvatarStorageBlob).filter(AvatarStorageBlob.avatar_token == old_token).delete()
    if old_key:
        old_artifact = db.query(ObjectArtifact).filter(ObjectArtifact.object_key == old_key).first()
        backend = old_artifact.storage_backend if old_artifact else None
        delete_raw_object(old_key, storage_backend=backend)
        if old_artifact:
            db.delete(old_artifact)
    db.commit()


def save_user_avatar(
    db: Session,
    *,
    user: User,
    raw_bytes: bytes,
    declared_filename: Optional[str] = None,
    declared_content_type: Optional[str] = None,
) -> tuple[str, tuple[int, int]]:
    """
    Validate, process, and persistently store a user's new profile picture.
    Uses atomic replacement: new object is stored and DB committed before removing any old image.
    """
    processed_bytes, mime_type, ext, dims = validate_and_process_avatar(
        raw_bytes,
        declared_filename=declared_filename,
        declared_content_type=declared_content_type,
    )

    old_key = user.avatar_object_key
    old_token = user.avatar_token

    new_token = f"avt_{secrets.token_urlsafe(24)}"
    object_key = f"avatars/{new_token}.{ext}"
    backend_used, bucket_name = put_raw_object(object_key, processed_bytes, mime_type)

    settings = get_settings()
    if backend_used != "s3_r2" and settings.ENVIRONMENT.lower() == "production":
        # Persist compressed avatar in DB fallback table if running on an ephemeral container FS without S3/R2
        db.add(
            AvatarStorageBlob(
                user_id=user.id,
                avatar_token=new_token,
                content_type=mime_type,
                data=processed_bytes,
            )
        )

    import hashlib

    sha256_hash = hashlib.sha256(processed_bytes).hexdigest()
    artifact = ObjectArtifact(
        user_id=user.id,
        object_key=object_key,
        original_filename=f"{new_token}.{ext}",
        content_type=mime_type,
        byte_size=len(processed_bytes),
        sha256_hash=sha256_hash,
        storage_backend=backend_used,
        bucket=bucket_name[:128],
    )
    db.add(artifact)

    now = datetime.now(timezone.utc)
    user.avatar_token = new_token
    user.avatar_object_key = object_key
    user.avatar_mime = mime_type
    user.avatar_updated_at = now
    db.commit()
    db.refresh(user)

    # Safe cleanup of previous avatar after new avatar is safely persisted
    if old_key or old_token:
        _cleanup_old_avatar(db, old_key=old_key, old_token=old_token)

    return build_avatar_url(user) or "", dims


def remove_user_avatar(db: Session, *, user: User) -> bool:
    """Clear a user's profile picture reference and purge the stored image safely."""
    old_key = user.avatar_object_key
    old_token = user.avatar_token
    if not old_key and not old_token:
        return False

    user.avatar_token = None
    user.avatar_object_key = None
    user.avatar_mime = None
    user.avatar_updated_at = None
    db.commit()
    db.refresh(user)

    _cleanup_old_avatar(db, old_key=old_key, old_token=old_token)
    return True


def load_avatar_by_token(db: Session, avatar_token: str) -> Optional[tuple[bytes, str]]:
    """Retrieve avatar image bytes strictly by opaque active token without exposing internal keys."""
    if not avatar_token or not TOKEN_PATTERN.match(avatar_token):
        return None

    user = db.query(User).filter(User.avatar_token == avatar_token).first()
    if not user or not user.avatar_object_key:
        return None

    artifact = (
        db.query(ObjectArtifact)
        .filter(ObjectArtifact.object_key == user.avatar_object_key)
        .first()
    )
    backend = artifact.storage_backend if artifact else "local_object_store"
    content_type = user.avatar_mime or (artifact.content_type if artifact else "image/webp")

    raw = get_raw_object(user.avatar_object_key, storage_backend=backend)
    if raw is not None:
        return raw, content_type

    blob = (
        db.query(AvatarStorageBlob)
        .filter(AvatarStorageBlob.avatar_token == avatar_token)
        .first()
    )
    if blob is not None:
        return bytes(blob.data), blob.content_type

    return None
