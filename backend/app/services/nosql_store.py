"""NoSQL Document Store supporting MongoDB (PyMongo) with sanitized local NDJSON collection fallback."""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from pymongo import MongoClient

from app.core.config import get_settings

SENSITIVE_KEYS = {"pin", "otp", "cvv", "password", "password_hash", "token", "secret", "mfa_secret"}
_MONGO_CLIENT: Optional[MongoClient] = None


def _sanitize_document(obj: Any) -> Any:
    """Recursively strip raw PINs, OTPs, CVVs, passwords, and tokens before NoSQL storage."""
    if isinstance(obj, dict):
        return {
            k: ("[REDACTED]" if str(k).lower() in SENSITIVE_KEYS else _sanitize_document(v))
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [_sanitize_document(v) for v in obj]
    return obj


def _local_collection_path(collection: str) -> Path:
    settings = get_settings()
    base = Path(settings.LOCAL_NOSQL_DIR)
    base.mkdir(parents=True, exist_ok=True)
    safe_name = "".join(ch for ch in collection if ch.isalnum() or ch in ("_", "-")) or "events"
    return base / f"{safe_name}.jsonl"


def _get_mongo_db():
    global _MONGO_CLIENT
    settings = get_settings()
    uri = (settings.MONGODB_URI or "").strip()
    if not uri:
        return None
    try:
        if _MONGO_CLIENT is None:
            _MONGO_CLIENT = MongoClient(uri, serverSelectionTimeoutMS=1500)
        return _MONGO_CLIENT[settings.MONGODB_DB_NAME]
    except Exception:
        return None


def insert_nosql_document(collection: str, document: Dict[str, Any]) -> Dict[str, Any]:
    """Insert a sanitized unstructured telemetry/audit document into MongoDB or local NDJSON collection."""
    clean_doc = _sanitize_document(document)
    clean_doc.setdefault("recorded_at", datetime.now(timezone.utc).isoformat())

    mongo_db = _get_mongo_db()
    if mongo_db is not None:
        try:
            res = mongo_db[collection].insert_one(dict(clean_doc))
            return {"backend": "mongodb", "collection": collection, "inserted_id": str(res.inserted_id)}
        except Exception:
            pass

    path = _local_collection_path(collection)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(clean_doc, ensure_ascii=False, default=str) + "\n")
    return {"backend": "local_document_store", "collection": collection, "path": str(path)}


def list_nosql_documents(collection: str, user_id: int, limit: int = 20) -> List[Dict[str, Any]]:
    """Query recent user-scoped NoSQL telemetry documents cleanly."""
    mongo_db = _get_mongo_db()
    if mongo_db is not None:
        try:
            cursor = (
                mongo_db[collection]
                .find({"user_id": user_id}, {"_id": 0})
                .sort("recorded_at", -1)
                .limit(limit)
            )
            return list(cursor)
        except Exception:
            pass

    path = _local_collection_path(collection)
    if not path.exists():
        return []
    matched: List[Dict[str, Any]] = []
    for line in reversed(path.read_text(encoding="utf-8").splitlines()):
        if not line.strip():
            continue
        try:
            doc = json.loads(line)
            if doc.get("user_id") == user_id:
                matched.append(doc)
                if len(matched) >= limit:
                    break
        except json.JSONDecodeError:
            continue
    return matched


def get_nosql_status() -> Dict[str, Any]:
    """Report active NoSQL backend and document counts."""
    settings = get_settings()
    base = Path(settings.LOCAL_NOSQL_DIR)
    local_docs = 0
    if base.exists():
        for file_path in base.glob("*.jsonl"):
            local_docs += sum(1 for line in file_path.read_text(encoding="utf-8").splitlines() if line.strip())

    mongo_configured = bool((settings.MONGODB_URI or "").strip())
    mongo_connected = False
    if mongo_configured:
        mongo_db = _get_mongo_db()
        if mongo_db is not None:
            try:
                mongo_db.command("ping")
                mongo_connected = True
            except Exception:
                mongo_connected = False

    return {
        "target": "NoSQL",
        "backend": "mongodb" if mongo_connected else "local_document_store",
        "mongodb_configured": mongo_configured,
        "mongodb_connected": mongo_connected,
        "local_documents": local_docs,
    }


def purge_user_nosql_documents(user_id: int) -> int:
    """Delete all user-scoped telemetry documents from MongoDB and local NDJSON stores."""
    removed = 0
    mongo_db = _get_mongo_db()
    if mongo_db is not None:
        for coll in ("fraud_telemetry", "statement_imports"):
            try:
                res = mongo_db[coll].delete_many({"user_id": user_id})
                removed += int(res.deleted_count or 0)
            except Exception:
                pass

    settings = get_settings()
    base = Path(settings.LOCAL_NOSQL_DIR)
    if base.exists():
        for file_path in base.glob("*.jsonl"):
            kept: List[str] = []
            for line in file_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    doc = json.loads(line)
                    if doc.get("user_id") == user_id:
                        removed += 1
                        continue
                except json.JSONDecodeError:
                    pass
                kept.append(line)
            file_path.write_text("\n".join(kept) + ("\n" if kept else ""), encoding="utf-8")
    return removed
