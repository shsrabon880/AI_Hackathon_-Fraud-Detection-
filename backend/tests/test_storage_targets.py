from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.knowledge_base import KNOWLEDGE_BASE_ENTRIES, retrieve_knowledge_entries
from app.db.database import Base
from app.graph.network_analyzer import analyze_transaction_graph
from app.services.cache_store import (
    cache_get_json,
    cache_set_json,
    check_sliding_window_rate_limit,
    get_cache_status,
)
from app.services.graph_store import get_graph_db_status
from app.services.nosql_store import get_nosql_status, insert_nosql_document, list_nosql_documents
from app.services.object_store import get_object_storage_status, read_object_artifact_bytes, store_object_artifact
from app.services.vector_store import (
    compute_text_embedding,
    cosine_similarity,
    ensure_knowledge_vectors_indexed,
    get_vector_status,
    query_semantic_vectors,
)


def _make_in_memory_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)()


def test_cache_kv_and_sliding_window_rate_limit():
    backend = cache_set_json("test:ip:1.2.3.4", {"risk": 12, "country": "BD"}, ttl_seconds=60)
    assert backend in ("redis", "memory_kv")
    assert cache_get_json("test:ip:1.2.3.4")["country"] == "BD"

    key = "test-rate-limit-key-storage"
    allowed1, count1 = check_sliding_window_rate_limit(key, max_requests=2, window_seconds=60)
    allowed2, count2 = check_sliding_window_rate_limit(key, max_requests=2, window_seconds=60)
    allowed3, _ = check_sliding_window_rate_limit(key, max_requests=2, window_seconds=60)
    assert allowed1 is True and count1 == 1
    assert allowed2 is True and count2 == 2
    assert allowed3 is False

    status = get_cache_status()
    assert status["target"] == "Cache / KV"


def test_vector_db_embeddings_and_hybrid_rag_retrieval():
    v1 = compute_text_embedding("bKash Nagad recipient lookup check before sending money")
    v2 = compute_text_embedding("Check recipient number safety before bKash transfer")
    v3 = compute_text_embedding("Totally unrelated astronomy telescope nebula")
    assert len(v1) == 256
    assert cosine_similarity(v1, v2) > cosine_similarity(v1, v3)

    db = _make_in_memory_db()
    try:
        indexed = ensure_knowledge_vectors_indexed(db, KNOWLEDGE_BASE_ENTRIES)
        assert indexed == len(KNOWLEDGE_BASE_ENTRIES)
        hits = query_semantic_vectors(db, "verify recipient account before sending bKash", top_k=2)
        assert len(hits) == 2
        assert hits[0]["topic"] == "recipient_lookup"

        entries, best = retrieve_knowledge_entries("verify recipient safety", top_k=2, db=db)
        assert best == "recipient_lookup"
        assert entries[0]["topic"] == "recipient_lookup"
        assert get_vector_status(db)["indexed_vectors"] == len(KNOWLEDGE_BASE_ENTRIES)
    finally:
        db.close()


def test_object_storage_and_nosql_sanitization(tmp_path, monkeypatch):
    from app.core import config as cfg_mod

    settings = cfg_mod.get_settings()
    monkeypatch.setattr(settings, "LOCAL_OBJECT_STORAGE_DIR", str(tmp_path / "obj"))
    monkeypatch.setattr(settings, "LOCAL_NOSQL_DIR", str(tmp_path / "nosql"))

    db = _make_in_memory_db()
    try:
        payload = b"tx_ref,amount,recipient\nOBJ-1,5000,Store\n"
        artifact = store_object_artifact(
            db, user_id=7, filename="statement.csv", content=payload, content_type="text/csv"
        )
        assert artifact.storage_backend == "local_object_store"
        assert read_object_artifact_bytes(artifact) == payload
        assert get_object_storage_status(db)["stored_objects"] == 1
    finally:
        db.close()

    insert_nosql_document(
        "fraud_telemetry",
        {"user_id": 7, "tx_ref": "NOSQL-1", "pin": "1234", "otp": "999999", "risk_score": 82.0},
    )
    docs = list_nosql_documents("fraud_telemetry", user_id=7, limit=5)
    assert len(docs) == 1
    assert docs[0]["pin"] == "[REDACTED]"
    assert docs[0]["otp"] == "[REDACTED]"
    assert docs[0]["risk_score"] == 82.0
    assert list_nosql_documents("fraud_telemetry", user_id=99, limit=5) == []
    assert get_nosql_status()["local_documents"] == 1


def test_graph_db_status_and_analyzer_metadata():
    tx = SimpleNamespace(
        tx_ref="GR-1",
        amount=10000.0,
        risk_score=85.0,
        device_label="Pixel-8",
        ip_address="103.5.5.5",
        source_institution="bKash",
        recipient_account_masked="****9876",
        recipient_name="Test Hub",
    )
    res = analyze_transaction_graph([tx], [])
    assert res["graph_backend"] in ("neo4j", "networkx_embedded")
    assert res["node_count"] >= 4
    assert get_graph_db_status()["target"] == "Graph DB"
