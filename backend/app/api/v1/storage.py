import os
import re
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, verify_csrf_if_cookie_auth
from app.core.config import get_settings
from app.core.knowledge_base import KNOWLEDGE_BASE_ENTRIES
from app.db.database import get_db
from app.models.models import ObjectArtifact, User
from app.services.cache_store import get_cache_status
from app.services.graph_store import get_graph_db_status
from app.services.nosql_store import get_nosql_status, list_nosql_documents
from app.services.object_store import get_object_storage_status, read_object_artifact_bytes
from app.services.vector_store import ensure_knowledge_vectors_indexed, get_vector_status

router = APIRouter(prefix="/storage", tags=["Storage Targets"])
settings = get_settings()


def build_storage_targets_summary(db: Session) -> dict:
    """Assemble live status for all implemented Storage Targets."""
    db_url = settings.DATABASE_URL.strip().lower()
    relational_backend = "postgres" if "postgres" in db_url else ("mysql" if "mysql" in db_url else "sqlite_wal")
    relational_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        relational_ok = False

    targets = [
        {
            "target": "Relational DB",
            "backend": relational_backend,
            "connected": relational_ok,
            "details": "SQLAlchemy + PostgreSQL/SQLite WAL ACID storage",
        },
        get_cache_status(),
        get_vector_status(db),
        get_object_storage_status(db),
        get_graph_db_status(),
        get_nosql_status(),
    ]
    return {"targets": targets, "active_count": len(targets)}


@router.get("/status")
def get_storage_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Return active backend status for Relational, Cache/KV, Vector DB, Object Storage, Graph DB, and NoSQL."""
    return build_storage_targets_summary(db)


@router.get("/objects")
def list_stored_objects(
    limit: int = Query(default=25, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List user-isolated statement artifacts persisted in Object Storage (S3/R2/local vault)."""
    items = (
        db.query(ObjectArtifact)
        .filter(ObjectArtifact.user_id == user.id)
        .order_by(ObjectArtifact.created_at.desc(), ObjectArtifact.id.desc())
        .limit(limit)
        .all()
    )
    return {
        "items": [
            {
                "id": o.id,
                "object_key": o.object_key,
                "original_filename": o.original_filename,
                "content_type": o.content_type,
                "byte_size": o.byte_size,
                "sha256_hash": o.sha256_hash,
                "storage_backend": o.storage_backend,
                "bucket": o.bucket,
                "created_at": o.created_at,
            }
            for o in items
        ]
    }


@router.get("/objects/download")
def download_stored_object(
    object_key: str = Query(..., min_length=3),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Securely download an owned statement artifact from Object Storage."""
    artifact = (
        db.query(ObjectArtifact)
        .filter(ObjectArtifact.object_key == object_key, ObjectArtifact.user_id == user.id)
        .first()
    )
    if not artifact:
        raise HTTPException(status_code=404, detail="Stored object not found.")
    data = read_object_artifact_bytes(artifact)
    if data is None:
        raise HTTPException(status_code=404, detail="Object payload missing from storage backend.")
    safe_download_name = re.sub(r"[^A-Za-z0-9._-]+", "_", os.path.basename(artifact.original_filename or "artifact.bin"))[:100] or "artifact.bin"
    return Response(
        content=data,
        media_type=artifact.content_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_download_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/telemetry")
def list_user_nosql_telemetry(
    collection: str = Query(default="fraud_telemetry", pattern="^(fraud_telemetry|statement_imports)$"),
    limit: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
):
    """Inspect user-scoped unstructured fraud & import telemetry documents from the NoSQL store."""
    return {"collection": collection, "items": list_nosql_documents(collection, user.id, limit=limit)}


@router.post("/vectors/reindex")
def reindex_vector_embeddings(
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    """Recompute and index FinSphere RAG Knowledge Base vectors into VectorDB."""
    newly_indexed = ensure_knowledge_vectors_indexed(db, KNOWLEDGE_BASE_ENTRIES)
    return {"newly_indexed": newly_indexed, "vector_status": get_vector_status(db)}
