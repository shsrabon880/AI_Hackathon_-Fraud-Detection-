"""Fraud Incident Details, Multi-Page PDF Generation, Evidence Verification & Report Management APIs."""

from datetime import datetime, timezone
import hashlib
import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import (
    check_rate_limit,
    get_current_user,
    verify_csrf_if_cookie_auth,
    write_audit_log,
)
from app.db.database import get_db
from app.models.models import AuditLog, FraudIncidentReport, User
from app.services.report_pdf_service import (
    assemble_incident_bundle,
    generate_fraud_incident_pdf_report,
    load_report_pdf_bytes,
)

router = APIRouter(prefix="/reports", tags=["Fraud Incident Reports"])


class GenerateReportRequest(BaseModel):
    transaction_id: Optional[int] = Field(default=None, ge=1)
    tx_ref: Optional[str] = Field(default=None, max_length=96)
    alert_id: Optional[int] = Field(default=None, ge=1)
    recipient_query: Optional[str] = Field(default=None, max_length=120)


def _iso_utc(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    aware = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return aware.astimezone(timezone.utc).isoformat()


def _serialize_report(r: FraudIncidentReport, include_manifest: bool = False) -> dict:
    try:
        summary = json.loads(r.summary_json or "{}")
    except Exception:
        summary = {}
    out = {
        "id": r.id,
        "report_id": r.report_id,
        "incident_ref": r.incident_ref,
        "transaction_id": r.transaction_id,
        "alert_id": r.alert_id,
        "recipient_ref": r.recipient_ref,
        "report_version": r.report_version,
        "risk_score": r.risk_score,
        "risk_classification": r.risk_classification,
        "incident_status": r.incident_status,
        "report_status": r.report_status,
        "pdf_sha256": r.pdf_sha256,
        "pdf_byte_size": r.pdf_byte_size,
        "summary": summary,
        "created_at": _iso_utc(r.created_at),
        "last_downloaded_at": _iso_utc(r.last_downloaded_at),
        "download_url": f"/api/v1/reports/{r.report_id}/download",
    }
    if include_manifest:
        try:
            out["manifest"] = json.loads(r.manifest_json or "{}")
        except Exception:
            out["manifest"] = {}
    return out


def _get_authorized_report(db: Session, report_id: str, user: User) -> FraudIncidentReport:
    report = (
        db.query(FraudIncidentReport)
        .filter(FraudIncidentReport.report_id == report_id.strip())
        .first()
    )
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident report not found.")
    if user.role != "admin" and report.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access another user's fraud incident report.",
        )
    return report


@router.get("/incidents/{incident_ref}")
def get_incident_details_and_evidence(
    incident_ref: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve authorized incident details, evidence items, and PDF sufficiency status."""
    ref = incident_ref.strip()
    tx_id = int(ref) if ref.isdigit() else None
    alert_id = int(ref[6:]) if ref.upper().startswith("ALERT-") and ref[6:].isdigit() else None

    bundle = assemble_incident_bundle(
        db,
        requesting_user=user,
        transaction_id=tx_id,
        tx_ref=None if (tx_id or alert_id) else ref,
        alert_id=alert_id,
    )
    tx = bundle["transaction"]
    ra = bundle["assessment"]
    return {
        "incident_ref": bundle["incident_ref"],
        "risk_score": bundle["risk_score"],
        "risk_classification": bundle["risk_classification"],
        "incident_status": bundle["incident_status"],
        "sufficient_data": True,
        "transaction": (
            {
                "id": tx.id,
                "tx_ref": tx.tx_ref,
                "amount": tx.amount,
                "currency": tx.currency,
                "tx_type": tx.tx_type,
                "recipient_name": tx.recipient_name,
                "recipient_account_masked": tx.recipient_account_masked,
                "source_institution": tx.source_institution,
                "dest_institution": tx.dest_institution,
                "status": tx.status,
                "ip_address": tx.ip_address,
                "location_label": tx.location_label,
                "device_label": tx.device_label,
                "tx_timestamp": _iso_utc(tx.tx_timestamp),
            }
            if tx
            else None
        ),
        "assessment": (
            {
                "overall_score": ra.overall_score,
                "ml_score": ra.ml_score,
                "graph_score": ra.graph_score,
                "rule_score": ra.rule_score,
                "recommended_action": ra.recommended_action,
                "agent_rationale": ra.agent_rationale,
                "human_decision": ra.human_decision,
            }
            if ra
            else None
        ),
        "alerts_count": len(bundle["related_alerts"]),
        "artifacts_count": len(bundle["artifacts"]),
    }


@router.post("/generate")
def create_fraud_incident_report(
    payload: GenerateReportRequest,
    request: Request,
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    """Generate and persistently store a verifiable Fraud Incident PDF report from DB evidence."""
    client_ip = request.client.host if request.client else "127.0.0.1"
    check_rate_limit(f"report-gen:{user.id}", max_requests=20, window_seconds=60)

    if (
        payload.transaction_id is None
        and not (payload.tx_ref or "").strip()
        and payload.alert_id is None
        and not (payload.recipient_query or "").strip()
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide a transaction_id, tx_ref, alert_id, or recipient_query to generate a report.",
        )

    report = generate_fraud_incident_pdf_report(
        db,
        requesting_user=user,
        transaction_id=payload.transaction_id,
        tx_ref=payload.tx_ref,
        alert_id=payload.alert_id,
        recipient_query=payload.recipient_query,
    )

    write_audit_log(
        db,
        user_id=user.id,
        actor_email=user.email,
        action="INCIDENT_REPORT_GENERATED",
        resource_type="fraud_incident_report",
        resource_id=report.report_id,
        ip_address=client_ip,
        details={
            "incident_ref": report.incident_ref,
            "risk_score": report.risk_score,
            "pdf_sha256": report.pdf_sha256[:16],
        },
    )

    return {
        "message": "Fraud Incident PDF report generated and stored securely.",
        "report": _serialize_report(report, include_manifest=True),
    }


@router.get("")
def list_incident_reports(
    search: Optional[str] = Query(default=None, max_length=100),
    risk_classification: Optional[str] = Query(default=None, max_length=48),
    incident_status: Optional[str] = Query(default=None, max_length=48),
    date_from: Optional[str] = Query(default=None, max_length=32),
    date_to: Optional[str] = Query(default=None, max_length=32),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List authorized user's generated reports (admins may audit all reports) with search & filters."""
    q = db.query(FraudIncidentReport)
    if user.role != "admin":
        q = q.filter(FraudIncidentReport.user_id == user.id)

    if risk_classification and risk_classification != "all":
        q = q.filter(FraudIncidentReport.risk_classification == risk_classification)

    if incident_status and incident_status != "all":
        q = q.filter(FraudIncidentReport.incident_status == incident_status)

    rows = q.order_by(FraudIncidentReport.created_at.desc()).limit(100).all()

    filtered = []
    search_q = (search or "").strip().lower()
    for r in rows:
        created = r.created_at if r.created_at.tzinfo else r.created_at.replace(tzinfo=timezone.utc)
        if date_from:
            try:
                df = datetime.fromisoformat(date_from).replace(tzinfo=timezone.utc)
                if created < df:
                    continue
            except ValueError:
                pass
        if date_to:
            try:
                dt_end = datetime.fromisoformat(date_to).replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)
                if created > dt_end:
                    continue
            except ValueError:
                pass
        if search_q:
            hay = f"{r.report_id} {r.incident_ref} {r.incident_status} {r.risk_classification} {r.recipient_ref or ''}".lower()
            if search_q not in hay:
                continue
        filtered.append(_serialize_report(r, include_manifest=False))

    return {"items": filtered, "total": len(filtered)}


@router.get("/{report_id}")
def get_incident_report_detail(
    report_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return full report metadata, tamper-evident evidence manifest, and generation/download audit trail."""
    report = _get_authorized_report(db, report_id, user)
    audits = (
        db.query(AuditLog)
        .filter(AuditLog.resource_id == report.report_id)
        .order_by(AuditLog.created_at.desc())
        .limit(20)
        .all()
    )
    out = _serialize_report(report, include_manifest=True)
    out["audit_trail"] = [
        {
            "id": a.id,
            "action": a.action,
            "actor_email": a.actor_email,
            "ip_address": a.ip_address,
            "status": a.status,
            "created_at": _iso_utc(a.created_at),
        }
        for a in audits
    ]
    return out


@router.get("/{report_id}/download")
def download_incident_report_pdf(
    report_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Securely download the generated backend PDF with user isolation and audit logging."""
    client_ip = request.client.host if request.client else "127.0.0.1"
    check_rate_limit(f"report-dl:{user.id}", max_requests=40, window_seconds=60)

    report = _get_authorized_report(db, report_id, user)
    pdf_bytes = load_report_pdf_bytes(db, report)
    if pdf_bytes is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored PDF file could not be located in object storage.",
        )

    actual_sha = hashlib.sha256(pdf_bytes).hexdigest()
    if actual_sha != report.pdf_sha256:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Stored PDF failed SHA-256 integrity check.",
        )

    report.last_downloaded_at = datetime.now(timezone.utc)
    db.commit()

    write_audit_log(
        db,
        user_id=user.id,
        actor_email=user.email,
        action="INCIDENT_REPORT_DOWNLOADED",
        resource_type="fraud_incident_report",
        resource_id=report.report_id,
        ip_address=client_ip,
        details={"pdf_sha256": actual_sha[:16]},
    )

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="FraudShield_Report_{report.report_id}.pdf"',
            "X-Report-ID": report.report_id,
            "X-Report-Version": report.report_version,
            "X-Report-SHA256": actual_sha,
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/{report_id}/verify")
def verify_incident_report_integrity(
    report_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Recompute SHA-256 hash on stored PDF bytes and manifest to confirm tamper-evidence."""
    client_ip = request.client.host if request.client else "127.0.0.1"
    report = _get_authorized_report(db, report_id, user)
    pdf_bytes = load_report_pdf_bytes(db, report)

    computed_sha256 = hashlib.sha256(pdf_bytes).hexdigest() if pdf_bytes is not None else None
    file_intact = bool(computed_sha256 and computed_sha256 == report.pdf_sha256)

    try:
        manifest = json.loads(report.manifest_json or "{}")
    except Exception:
        manifest = {}

    write_audit_log(
        db,
        user_id=user.id,
        actor_email=user.email,
        action="INCIDENT_REPORT_VERIFIED",
        resource_type="fraud_incident_report",
        resource_id=report.report_id,
        ip_address=client_ip,
        details={"integrity_verified": file_intact},
    )

    return {
        "report_id": report.report_id,
        "report_version": report.report_version,
        "integrity_verified": file_intact,
        "stored_sha256": report.pdf_sha256,
        "computed_sha256": computed_sha256,
        "manifest": manifest,
        "disclaimer": "SHA-256 detects modifications to the PDF file since generation and does not independently serve as a legal digital signature.",
    }
