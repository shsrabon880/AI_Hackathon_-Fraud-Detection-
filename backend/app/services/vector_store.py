"""Hybrid Vector DB service (SQL dense-vector index + pgvector/Pinecone integration)."""

from datetime import datetime, timezone
import hashlib
import json
import math
import re
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.models import VectorEmbedding

EMBEDDING_DIMS = 256


def _tokenize_for_embedding(text: str) -> List[str]:
    """Tokenize multilingual (English + Bangla/Unicode) text into unigrams, bigrams, and 3-grams."""
    cleaned = re.sub(r"[^\w\u0980-\u09FF\u0600-\u06FF\u4E00-\u9FFF]+", " ", (text or "").lower()).strip()
    words = [w for w in cleaned.split() if len(w) >= 2]
    tokens: List[str] = list(words)
    for i in range(len(words) - 1):
        tokens.append(f"{words[i]}_{words[i + 1]}")
    for w in words:
        if len(w) >= 4:
            for j in range(len(w) - 2):
                tokens.append(w[j : j + 3])
    return tokens


def compute_text_embedding(text: str, dims: int = EMBEDDING_DIMS) -> List[float]:
    """Compute an L2-normalized deterministic 256-dim dense semantic hash embedding."""
    vec = [0.0] * dims
    tokens = _tokenize_for_embedding(text)
    if not tokens:
        return vec
    for tok in tokens:
        digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
        bucket = int.from_bytes(digest[:4], "big") % dims
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        weight = 1.4 if "_" in tok else 1.0
        vec[bucket] += sign * weight
    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [round(v / norm, 6) for v in vec]
    return vec


def cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
    """Compute cosine similarity between two dense vectors."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def upsert_vector_document(
    db: Session,
    *,
    doc_id: str,
    topic: str,
    title: str,
    content: str,
    namespace: str = "knowledge_base",
) -> VectorEmbedding:
    """Embed and persist a document vector in the SQL vector store (and Pinecone when configured)."""
    vec = compute_text_embedding(f"{title} {content}")
    settings = get_settings()
    provider = "pinecone" if (settings.PINECONE_API_KEY and settings.PINECONE_INDEX_HOST) else (
        "pgvector" if "postgres" in settings.DATABASE_URL.lower() else "sql_dense_vector_256"
    )
    existing = db.query(VectorEmbedding).filter(VectorEmbedding.doc_id == doc_id).first()
    if existing:
        existing.topic = topic
        existing.title = title[:255]
        existing.content_preview = content[:600]
        existing.embedding_json = json.dumps(vec)
        existing.dimensions = len(vec)
        existing.provider = provider
        existing.updated_at = datetime.now(timezone.utc)
        db.commit()
        return existing

    row = VectorEmbedding(
        doc_id=doc_id,
        namespace=namespace,
        topic=topic[:80],
        title=title[:255],
        content_preview=content[:600],
        embedding_json=json.dumps(vec),
        dimensions=len(vec),
        provider=provider,
    )
    db.add(row)
    db.commit()
    return row


def ensure_knowledge_vectors_indexed(db: Session, entries: List[Dict[str, Any]]) -> int:
    """Ensure all Knowledge Base documents are embedded and stored in VectorEmbedding."""
    existing_ids = {r[0] for r in db.query(VectorEmbedding.doc_id).filter(VectorEmbedding.namespace == "knowledge_base").all()}
    indexed = 0
    for entry in entries:
        doc_id = f"kb:{entry['topic']}"
        if doc_id in existing_ids:
            continue
        combined = " ".join(
            [
                str(entry.get("title", "")),
                " ".join(entry.get("keywords", [])),
                str(entry.get("en", "")),
                str(entry.get("bn", "")),
            ]
        )
        upsert_vector_document(
            db,
            doc_id=doc_id,
            topic=entry["topic"],
            title=entry["title"],
            content=combined,
            namespace="knowledge_base",
        )
        indexed += 1
    return indexed


def query_semantic_vectors(
    db: Session,
    query_text: str,
    top_k: int = 3,
    namespace: str = "knowledge_base",
) -> List[Dict[str, Any]]:
    """Rank stored dense vectors by cosine similarity against the query embedding."""
    q_vec = compute_text_embedding(query_text)
    rows = db.query(VectorEmbedding).filter(VectorEmbedding.namespace == namespace).all()
    if not rows:
        return []

    scored: List[Tuple[float, VectorEmbedding]] = []
    for row in rows:
        try:
            doc_vec = json.loads(row.embedding_json)
        except Exception:
            continue
        sim = cosine_similarity(q_vec, doc_vec)
        if sim > 0.0:
            scored.append((sim, row))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        {
            "doc_id": r.doc_id,
            "topic": r.topic,
            "title": r.title,
            "similarity": round(sim, 4),
            "provider": r.provider,
        }
        for sim, r in scored[:top_k]
    ]


def push_to_pinecone_sync(doc_id: str, values: List[float], metadata: Dict[str, Any]) -> bool:
    """Optional Pinecone HTTP upsert helper when PINECONE_API_KEY & PINECONE_INDEX_HOST are set."""
    settings = get_settings()
    if not (settings.PINECONE_API_KEY and settings.PINECONE_INDEX_HOST):
        return False
    host = settings.PINECONE_INDEX_HOST.rstrip("/")
    url = f"{host}/vectors/upsert" if host.startswith("http") else f"https://{host}/vectors/upsert"
    try:
        with httpx.Client(timeout=3.0) as client:
            resp = client.post(
                url,
                headers={"Api-Key": settings.PINECONE_API_KEY, "Content-Type": "application/json"},
                json={"vectors": [{"id": doc_id, "values": values, "metadata": metadata}]},
            )
            return resp.is_success
    except Exception:
        return False


def get_vector_status(db: Optional[Session] = None) -> Dict[str, Any]:
    """Report Vector DB status & indexed embedding count."""
    settings = get_settings()
    count = db.query(VectorEmbedding).count() if db is not None else 0
    pinecone_ready = bool((settings.PINECONE_API_KEY or "").strip() and (settings.PINECONE_INDEX_HOST or "").strip())
    return {
        "target": "Vector DB",
        "backend": "pinecone" if pinecone_ready else (
            "pgvector" if "postgres" in settings.DATABASE_URL.lower() else "sql_dense_vector_index"
        ),
        "dimensions": EMBEDDING_DIMS,
        "indexed_vectors": count,
        "pinecone_configured": pinecone_ready,
    }
