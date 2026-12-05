"""Pluggable Object Storage supporting S3 / Cloudflare R2 (SigV4) and immutable local object vault."""

from datetime import datetime, timezone
import hashlib
import hmac
from pathlib import Path
import re
from typing import Any, Dict, Optional
from urllib.parse import quote, urlparse

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.models import ObjectArtifact


def _safe_filename(filename: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (filename or "statement.bin").strip())
    return cleaned[:100] or "statement.bin"


def _s3_configured() -> bool:
    settings = get_settings()
    return bool(
        (settings.S3_ENDPOINT_URL or "").strip()
        and (settings.S3_BUCKET or "").strip()
        and (settings.S3_ACCESS_KEY_ID or "").strip()
        and (settings.S3_SECRET_ACCESS_KEY or "").strip()
    )


def _build_s3_signed_request(
    method: str,
    object_key: str,
    payload: bytes,
    content_type: str,
) -> tuple[str, dict[str, str]]:
    """Build AWS Signature Version 4 headers for S3 / Cloudflare R2 / MinIO HTTP requests."""
    settings = get_settings()
    endpoint = settings.S3_ENDPOINT_URL.rstrip("/")
    parsed = urlparse(endpoint)
    host = parsed.netloc
    canonical_uri = f"/{settings.S3_BUCKET}/{quote(object_key, safe='/')}"
    url = f"{endpoint}{canonical_uri}"

    now = datetime.now(timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = now.strftime("%Y%m%d")
    payload_hash = hashlib.sha256(payload).hexdigest()

    headers_to_sign = {
        "host": host,
        "x-amz-content-sha256": payload_hash,
        "x-amz-date": amz_date,
    }
    if content_type:
        headers_to_sign["content-type"] = content_type

    signed_headers = ";".join(sorted(headers_to_sign))
    canonical_headers = "".join(f"{k}:{headers_to_sign[k]}\n" for k in sorted(headers_to_sign))
    canonical_request = "\n".join([method, canonical_uri, "", canonical_headers, signed_headers, payload_hash])

    scope = f"{date_stamp}/{settings.S3_REGION}/s3/aws4_request"
    string_to_sign = "\n".join(
        ["AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canonical_request.encode("utf-8")).hexdigest()]
    )

    def _hmac(key: bytes, msg: str) -> bytes:
        return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()

    k_date = _hmac(("AWS4" + settings.S3_SECRET_ACCESS_KEY).encode("utf-8"), date_stamp)
    k_region = _hmac(k_date, settings.S3_REGION)
    k_service = _hmac(k_region, "s3")
    k_signing = _hmac(k_service, "aws4_request")
    signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    auth_header = (
        f"AWS4-HMAC-SHA256 Credential={settings.S3_ACCESS_KEY_ID}/{scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )
    out_headers = {
        "Authorization": auth_header,
        "x-amz-date": amz_date,
        "x-amz-content-sha256": payload_hash,
    }
    if content_type:
        out_headers["Content-Type"] = content_type
    return url, out_headers


def _local_object_path(object_key: str) -> Path:
    settings = get_settings()
    base = Path(settings.LOCAL_OBJECT_STORAGE_DIR).resolve()
    target = (base / object_key).resolve()
    if base not in target.parents and target != base:
        raise ValueError("Invalid object key path.")
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def store_object_artifact(
    db: Session,
    *,
    user_id: int,
    filename: str,
    content: bytes,
    content_type: str = "application/octet-stream",
) -> ObjectArtifact:
    """Persist raw uploaded statement bytes into S3/R2 (when configured) or immutable local object storage."""
    sha256_hash = hashlib.sha256(content).hexdigest()
    safe_name = _safe_filename(filename)
    object_key = f"users/{user_id}/{sha256_hash[:16]}_{safe_name}"

    existing = (
        db.query(ObjectArtifact)
        .filter(ObjectArtifact.user_id == user_id, ObjectArtifact.object_key == object_key)
        .first()
    )
    if existing:
        return existing

    settings = get_settings()
    backend_used = "local_object_store"
    bucket_name = settings.S3_BUCKET or "finsphere-local-vault"

    if _s3_configured():
        url, headers = _build_s3_signed_request("PUT", object_key, content, content_type)
        try:
            with httpx.Client(timeout=6.0) as client:
                resp = client.put(url, headers=headers, content=content)
                if resp.is_success:
                    backend_used = "s3_r2"
        except Exception:
            backend_used = "local_object_store"

    if backend_used == "local_object_store":
        path = _local_object_path(object_key)
        if not path.exists():
            path.write_bytes(content)

    artifact = ObjectArtifact(
        user_id=user_id,
        object_key=object_key,
        original_filename=safe_name,
        content_type=content_type[:120],
        byte_size=len(content),
        sha256_hash=sha256_hash,
        storage_backend=backend_used,
        bucket=bucket_name[:128],
    )
    db.add(artifact)
    db.commit()
    db.refresh(artifact)
    return artifact


def read_object_artifact_bytes(artifact: ObjectArtifact) -> Optional[bytes]:
    """Retrieve stored artifact bytes from S3/R2 or local immutable vault."""
    if artifact.storage_backend == "s3_r2" and _s3_configured():
        url, headers = _build_s3_signed_request("GET", artifact.object_key, b"", "")
        try:
            with httpx.Client(timeout=6.0) as client:
                resp = client.get(url, headers=headers)
                if resp.is_success:
                    return resp.content
        except Exception:
            pass

    path = _local_object_path(artifact.object_key)
    if path.exists():
        return path.read_bytes()
    return None


def put_raw_object(object_key: str, content: bytes, content_type: str) -> tuple[str, str]:
    """Write bytes to S3/R2 when configured, else local persistent object vault."""
    settings = get_settings()
    backend_used = "local_object_store"
    bucket_name = settings.S3_BUCKET or "finsphere-local-vault"

    if _s3_configured():
        url, headers = _build_s3_signed_request("PUT", object_key, content, content_type)
        try:
            with httpx.Client(timeout=8.0) as client:
                resp = client.put(url, headers=headers, content=content)
                if resp.is_success:
                    backend_used = "s3_r2"
        except Exception:
            backend_used = "local_object_store"

    if backend_used == "local_object_store":
        path = _local_object_path(object_key)
        path.write_bytes(content)

    return backend_used, bucket_name


def get_raw_object(object_key: str, storage_backend: str = "local_object_store") -> Optional[bytes]:
    """Fetch raw bytes from S3/R2 or local object vault."""
    if storage_backend == "s3_r2" and _s3_configured():
        url, headers = _build_s3_signed_request("GET", object_key, b"", "")
        try:
            with httpx.Client(timeout=6.0) as client:
                resp = client.get(url, headers=headers)
                if resp.is_success:
                    return resp.content
        except Exception:
            pass

    try:
        path = _local_object_path(object_key)
        if path.exists():
            return path.read_bytes()
    except ValueError:
        return None
    return None


def delete_raw_object(object_key: str, storage_backend: Optional[str] = None) -> None:
    """Safely delete an object from S3/R2 and/or local object vault (ignoring missing files)."""
    if (storage_backend == "s3_r2" or storage_backend is None) and _s3_configured():
        url, headers = _build_s3_signed_request("DELETE", object_key, b"", "")
        try:
            with httpx.Client(timeout=6.0) as client:
                client.delete(url, headers=headers)
        except Exception:
            pass

    try:
        path = _local_object_path(object_key)
        if path.exists() and path.is_file():
            path.unlink()
    except Exception:
        pass


def get_object_storage_status(db: Optional[Session] = None) -> Dict[str, Any]:
    """Report Object Storage backend & persisted artifact metrics."""
    settings = get_settings()
    total_objects = db.query(ObjectArtifact).count() if db is not None else 0
    return {
        "target": "Object Storage",
        "backend": "s3_r2" if _s3_configured() else "local_object_vault",
        "s3_r2_configured": _s3_configured(),
        "bucket": settings.S3_BUCKET or "finsphere-local-vault",
        "stored_objects": total_objects,
    }
