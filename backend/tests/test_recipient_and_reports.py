from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
from pathlib import Path
import sys
from types import SimpleNamespace

from fastapi import HTTPException
from pypdf import PdfReader
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.api.v1.recipient_intel import (  # noqa: E402
    UnifiedLookupRequest,
    clear_recipient_search_history,
    list_recipient_search_history,
    unified_recipient_lookup,
)
from app.api.v1.reports import (  # noqa: E402
    GenerateReportRequest,
    create_fraud_incident_report,
    download_incident_report_pdf,
    get_incident_details_and_evidence,
    get_incident_report_detail,
    list_incident_reports,
    verify_incident_report_integrity,
)
from app.core.config import get_settings  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.database import Base  # noqa: E402
from app.models.models import (  # noqa: E402
    AuditLog,
    Device,
    ObjectArtifact,
    RiskAssessment,
    SecurityAlert,
    Transaction,
    User,
)
from app.services.cache_store import _LOCK, _RATE_BUCKETS  # noqa: E402


def _dummy_request(host: str = "127.0.0.1"):
    return SimpleNamespace(client=SimpleNamespace(host=host))


@pytest.fixture()
def report_env(tmp_path):
    db_file = tmp_path / "reports_test.db"
    storage_dir = tmp_path / "object_storage"
    storage_dir.mkdir(parents=True, exist_ok=True)

    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSession()

    now = datetime.now(timezone.utc)
    u1 = User(
        user_code="USR-RPT-1",
        full_name="Srabon Rahman",
        email="srabon_rpt@finsphere.ai",
        password_hash=hash_password("StrongPass#2026"),
        role="user",
        status="active",
        email_verified=True,
    )
    u2 = User(
        user_code="USR-RPT-2",
        full_name="Intruder User",
        email="other_rpt@finsphere.ai",
        password_hash=hash_password("StrongPass#2026"),
        role="user",
        status="active",
        email_verified=True,
    )
    admin = User(
        user_code="USR-ADMIN-1",
        full_name="Security Admin",
        email="admin_rpt@finsphere.ai",
        password_hash=hash_password("StrongPass#2026"),
        role="admin",
        status="active",
        email_verified=True,
    )
    db.add_all([u1, u2, admin])
    db.commit()
    db.refresh(u1)
    db.refresh(u2)
    db.refresh(admin)

    dev = Device(
        user_id=u1.id,
        device_fingerprint="fp-rpt-01",
        device_name="Windows Chrome Desktop",
        device_model="PC Workstation",
        os="Windows",
        browser="Chrome",
        ip_address="103.21.244.0",
        approx_location="Moscow, Russia",
        trust_status="suspicious",
        risk_score=88.0,
    )
    db.add(dev)
    db.commit()
    db.refresh(dev)

    # Create multiple transactions referencing the same suspicious recipient to test multi-page / multi-record PDFs
    txs = []
    for i in range(6):
        tx = Transaction(
            user_id=u1.id,
            device_id=dev.id,
            tx_ref=f"TX-CRIT-900{i}",
            tx_timestamp=now - timedelta(hours=i + 1),
            amount=145000.0 + i * 5000,
            currency="BDT",
            tx_type="Cash Out",
            sender_name=u1.full_name,
            recipient_name="Offshore Mule Wallet",
            recipient_account_masked="****4433",
            source_institution="BRAC Bank",
            dest_institution="External Mule MFS",
            status="Auto-Rejected" if i == 0 else "Flagged",
            device_label=dev.device_name,
            ip_address="103.21.244.0",
            location_label="Moscow, Russia",
            latitude=55.7558,
            longitude=37.6173,
            risk_score=92.0 if i == 0 else 84.0,
            risk_level="Critical Risk",
            auto_rejected_at=now if i == 0 else None,
            source_file_hash="a" * 64 if i == 0 else None,
        )
        db.add(tx)
        db.commit()
        db.refresh(tx)
        txs.append(tx)

    primary_tx = txs[0]
    ra = RiskAssessment(
        transaction_id=primary_tx.id,
        user_id=u1.id,
        ip_address="103.21.244.0",
        overall_score=92.0,
        risk_level="Critical Risk",
        ml_score=89.5,
        graph_score=94.0,
        rule_score=91.0,
        indicators_json=json.dumps(["TOR exit node IP", "High-value cash-out fan-out"]),
        feature_explanations_json=json.dumps([
            {
                "feature": "ip_reputation",
                "label": "High-Risk Exit Node IP",
                "raw_value": "103.21.244.0",
                "contribution_points": 42,
                "severity": "critical",
                "explanation": "IP address matched known proxy/TOR node.",
            },
            {
                "feature": "amount_spike",
                "label": "Abnormal Cash-Out Spike",
                "raw_value": "145000 BDT",
                "contribution_points": 32,
                "severity": "high",
                "explanation": "Exceeds historical baseline velocity.",
            },
        ]),
        recommended_action="Critical Risk (80-100%) - Auto-Rejected.",
        agent_rationale="Rule + ML + Graph fusion flagged severe mule indicators.",
        human_decision="Confirmed Fraud",
        reviewed_by=u1.email,
    )
    alert = SecurityAlert(
        user_id=u1.id,
        transaction_id=primary_tx.id,
        device_id=dev.id,
        severity="critical",
        title="Critical Mule Cash-Out Blocked",
        description="Automated safeguard blocked 145,000 BDT transfer.",
        status="open",
    )
    art = ObjectArtifact(
        user_id=u1.id,
        object_key="users/1/sample_statement.csv",
        original_filename="statement.csv",
        content_type="text/csv",
        byte_size=256,
        sha256_hash="b" * 64,
        storage_backend="local_object_store",
        bucket="finsphere-local-vault",
    )
    db.add_all([ra, alert, art])
    db.commit()
    db.refresh(alert)

    settings = get_settings()
    prev_dir = settings.LOCAL_OBJECT_STORAGE_DIR
    settings.LOCAL_OBJECT_STORAGE_DIR = str(storage_dir)
    with _LOCK:
        _RATE_BUCKETS.clear()

    try:
        yield {
            "db": db,
            "storage_dir": storage_dir,
            "u1": u1,
            "u2": u2,
            "admin": admin,
            "tx": primary_tx,
            "alert": alert,
        }
    finally:
        db.close()
        settings.LOCAL_OBJECT_STORAGE_DIR = prev_dir
        engine.dispose()


def test_unified_recipient_lookup_and_search_history(report_env):
    db = report_env["db"]
    u1: User = report_env["u1"]
    u2: User = report_env["u2"]

    # 1. Valid suspicious recipient via phone
    res_crit = unified_recipient_lookup(
        UnifiedLookupRequest(identifier_type="phone", query="01999884433", demo_mode=True),
        user=u1,
        _=None,
        db=db,
    )
    assert res_crit["risk_analysis"]["risk_score"] == 92.0
    assert res_crit["risk_analysis"]["risk_classification"] == "Critical Risk"
    assert res_crit["risk_analysis"]["critical_warning"] is True
    assert res_crit["risk_analysis"]["evidence_status"] == "Verified Fraud Incident"
    assert res_crit["profile"]["recorded_transactions_count"] == 6
    assert res_crit["pdf_report_eligibility"]["eligible"] is True

    # 2. Unknown recipient -> honest Insufficient Information
    res_unknown = unified_recipient_lookup(
        UnifiedLookupRequest(identifier_type="phone", query="01700001122", demo_mode=False),
        user=u1,
        _=None,
        db=db,
    )
    assert res_unknown["insufficient_information"] is True
    assert res_unknown["risk_analysis"]["evidence_status"] == "No Recorded Information"
    assert res_unknown["risk_analysis"]["risk_classification"] == "Normal / Review Risk"
    assert res_unknown["pdf_report_eligibility"]["eligible"] is False

    # 3. Search by Transaction ID
    res_tx = unified_recipient_lookup(
        UnifiedLookupRequest(identifier_type="transaction_id", query="TX-CRIT-9000", demo_mode=True),
        user=u1,
        _=None,
        db=db,
    )
    assert res_tx["profile"]["masked_account"] == "****4433"
    assert res_tx["pdf_report_eligibility"]["primary_tx_ref"] == "TX-CRIT-9000"

    # 4. Cross-user privacy: u2 searching TX-CRIT-9000 cannot see u1's transaction
    res_u2 = unified_recipient_lookup(
        UnifiedLookupRequest(identifier_type="transaction_id", query="TX-CRIT-9000", demo_mode=False),
        user=u2,
        _=None,
        db=db,
    )
    assert res_u2["insufficient_information"] is True
    assert res_u2["profile"]["recorded_transactions_count"] == 0

    # 5. History strictly isolated per user & clearable
    hist_u1 = list_recipient_search_history(limit=20, user=u1, db=db)
    assert len(hist_u1["items"]) == 3
    hist_u2 = list_recipient_search_history(limit=20, user=u2, db=db)
    assert len(hist_u2["items"]) == 1

    cleared = clear_recipient_search_history(user=u2, _=None, db=db)
    assert cleared["deleted_count"] == 1
    assert len(list_recipient_search_history(limit=20, user=u1, db=db)["items"]) == 3


def test_pdf_generation_download_integrity_rbac_and_missing_data(report_env):
    db = report_env["db"]
    u1: User = report_env["u1"]
    u2: User = report_env["u2"]
    admin: User = report_env["admin"]
    tx: Transaction = report_env["tx"]
    req = _dummy_request()

    # 1. Missing/unknown incident returns honest 422 explanation instead of fabricating a report
    with pytest.raises(HTTPException) as exc_missing:
        create_fraud_incident_report(
            GenerateReportRequest(tx_ref="TX-DOES-NOT-EXIST-999"),
            request=req,
            user=u1,
            _=None,
            db=db,
        )
    assert exc_missing.value.status_code == 422

    # 2. Incident inspection endpoint returns verified DB bundle
    inspected = get_incident_details_and_evidence(tx.tx_ref, user=u1, db=db)
    assert inspected["sufficient_data"] is True
    assert inspected["transaction"]["tx_ref"] == tx.tx_ref
    assert inspected["risk_classification"] == "Critical Risk"

    # 3. Generate real PDF report & inspect rendered PDF content via pypdf
    gen = create_fraud_incident_report(
        GenerateReportRequest(transaction_id=tx.id),
        request=req,
        user=u1,
        _=None,
        db=db,
    )
    rpt = gen["report"]
    report_id = rpt["report_id"]
    assert report_id.startswith("FSR-")
    assert rpt["risk_classification"] == "Critical Risk"
    assert len(rpt["pdf_sha256"]) == 64

    # 4. Download PDF & parse text from actual PDF bytes
    dl_resp = download_incident_report_pdf(report_id, request=req, user=u1, db=db)
    assert dl_resp.status_code == 200
    assert dl_resp.media_type == "application/pdf"
    assert dl_resp.headers["X-Report-SHA256"] == rpt["pdf_sha256"]

    reader = PdfReader(BytesIO(dl_resp.body))
    assert len(reader.pages) >= 2  # Formal multi-page evidence report
    full_pdf_text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "FRAUDSHIELD AI - FRAUD INCIDENT REPORT" in full_pdf_text
    assert report_id in full_pdf_text
    assert "TX-CRIT-9000" in full_pdf_text
    assert "145,000.00" in full_pdf_text
    assert "103.21.244.0" in full_pdf_text
    assert "This report is generated from records available within the FraudShield AI system." in full_pdf_text

    # 5. SHA-256 verification & audit log tracking
    verified = verify_incident_report_integrity(report_id, request=req, user=u1, db=db)
    assert verified["integrity_verified"] is True
    assert verified["stored_sha256"] == verified["computed_sha256"]
    assert verified["manifest"]["evidence_count"] >= 4

    # 6. Strict RBAC / user-level isolation: user 2 blocked (403); admin permitted
    with pytest.raises(HTTPException) as exc_u2_dl:
        download_incident_report_pdf(report_id, request=req, user=u2, db=db)
    assert exc_u2_dl.value.status_code == 403

    with pytest.raises(HTTPException) as exc_u2_detail:
        get_incident_report_detail(report_id, user=u2, db=db)
    assert exc_u2_detail.value.status_code == 403

    u2_list = list_incident_reports(
        search=None,
        risk_classification=None,
        incident_status=None,
        date_from=None,
        date_to=None,
        user=u2,
        db=db,
    )
    assert u2_list["total"] == 0

    admin_detail = get_incident_report_detail(report_id, user=admin, db=db)
    assert admin_detail["report_id"] == report_id
    actions = [a["action"] for a in admin_detail["audit_trail"]]
    assert "INCIDENT_REPORT_GENERATED" in actions
    assert "INCIDENT_REPORT_DOWNLOADED" in actions
    assert "INCIDENT_REPORT_VERIFIED" in actions

    # 7. Tamper detection: modifying stored PDF triggers integrity failure on verify & download
    pdf_path = report_env["storage_dir"] / "reports" / f"{report_id}.pdf"
    assert pdf_path.exists()
    pdf_path.write_bytes(b"%PDF-TAMPERED-CONTENT")
    tamper_check = verify_incident_report_integrity(report_id, request=req, user=u1, db=db)
    assert tamper_check["integrity_verified"] is False
    with pytest.raises(HTTPException) as exc_tampered_dl:
        download_incident_report_pdf(report_id, request=req, user=u1, db=db)
    assert exc_tampered_dl.value.status_code == 409
