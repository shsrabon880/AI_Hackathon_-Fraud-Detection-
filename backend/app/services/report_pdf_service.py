"""Backend Fraud Incident Evidence Collector, Tamper-Evident Manifest Builder, and Multi-Page PDF Renderer."""

from datetime import datetime, timezone
import hashlib
import json
import secrets
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from fpdf import FPDF
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import mask_account
from app.ml.risk_engine import classify_risk
from app.models.models import (
    AuditLog,
    Device,
    FraudIncidentReport,
    IncidentReportBlob,
    ObjectArtifact,
    RiskAssessment,
    SecurityAlert,
    Transaction,
    User,
)
from app.services.object_store import get_raw_object, put_raw_object

REPORT_VERSION = "1.0.0"

LEGAL_DISCLAIMER = (
    "This report is generated from records available within the FraudShield AI system. "
    "It summarizes recorded events and automated risk assessments. A fraud risk score or "
    "suspicious activity alert is not, by itself, proof of criminal conduct. The report should "
    "be reviewed alongside original transaction records and supporting evidence by the relevant "
    "financial institution or competent authority."
)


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
        "\u2014": "-",
        "\u2013": "-",
        "\u2192": "->",
        "\u2022": "*",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u00a0": " ",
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

        # Vector Shield Emblem on Header Left
        self.set_draw_color(167, 139, 250)
        self.set_fill_color(46, 34, 89)
        self.rect(12, 5, 13, 15, style="FD")
        self.set_font("Helvetica", "B", 9)
        self.set_text_color(255, 255, 255)
        self.set_xy(12, 9.5)
        self.cell(13, 5, "FS", align="C")

        # Formal Title & Subtitle
        self.set_xy(29, 4.5)
        self.set_font("Helvetica", "B", 13)
        self.set_text_color(255, 255, 255)
        self.cell(115, 6, "FRAUDSHIELD AI - FRAUD INCIDENT REPORT", ln=1)

        self.set_x(29)
        self.set_font("Helvetica", "", 8.5)
        self.set_text_color(203, 213, 225)
        self.cell(115, 5, "Financial Fraud Detection & Evidence Summary  |  Predict. Explain. Prevent. Protect.")

        # Top-Right Identifiers
        self.set_xy(142, 4.5)
        self.set_font("Helvetica", "B", 8)
        self.set_text_color(248, 250, 252)
        self.cell(56, 4.5, _pdf_safe(f"Report ID: {self.report_id}"), align="R", ln=1)
        self.set_x(142)
        self.set_font("Helvetica", "", 7.5)
        self.set_text_color(203, 213, 225)
        self.cell(56, 4, _pdf_safe(f"Incident: {self.incident_ref}"), align="R", ln=1)
        self.set_x(142)
        self.cell(56, 4, _pdf_safe(f"Generated: {self.generated_utc}"), align="R", ln=1)
        self.set_x(142)
        self.cell(56, 4, f"Version: {REPORT_VERSION}", align="R")

        self.set_y(31)

    def footer(self):
        self.set_y(-16)
        self.set_draw_color(203, 213, 225)
        self.line(12, self.get_y(), 198, self.get_y())
        self.set_y(-14)
        self.set_font("Helvetica", "I", 7)
        self.set_text_color(100, 116, 139)
        self.cell(
            135,
            5,
            "CONFIDENTIAL: Summary of FraudShield AI system records. Review alongside original bank/MFS evidence.",
            align="L",
        )
        self.set_font("Helvetica", "B", 7.5)
        self.cell(51, 5, f"Page {self.page_no()} of {{nb}}", align="R")

    def section_heading(self, title: str):
        if self.get_y() > 258:
            self.add_page()
        self.ln(2)
        self.set_fill_color(238, 242, 248)
        self.set_draw_color(81, 69, 205)
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(23, 32, 51)
        self.rect(12, self.get_y(), 1.6, 7, style="F")
        self.set_x(15)
        self.cell(183, 7, _pdf_safe(title), fill=True, ln=1)
        self.ln(1.5)

    def kv_table(self, rows: List[tuple[str, Any]]):
        label_w = 56
        val_w = 130
        for label, value in rows:
            val_text = _pdf_safe(value)
            # Estimate lines to prevent page split inside a row
            lines = max(1, len(self.multi_cell(val_w - 3, 5, val_text, dry_run=True, output="LINES")))
            row_h = max(6.5, lines * 5 + 2)
            if self.get_y() + row_h > 274:
                self.add_page()
            y0 = self.get_y()
            self.set_draw_color(226, 232, 240)
            self.set_fill_color(248, 250, 252)
            self.rect(12, y0, label_w, row_h, style="FD")
            self.set_fill_color(255, 255, 255)
            self.rect(12 + label_w, y0, val_w, row_h, style="FD")

            self.set_xy(14, y0 + 1)
            self.set_font("Helvetica", "B", 8)
            self.set_text_color(71, 85, 105)
            self.cell(label_w - 4, 5, _pdf_safe(label))

            self.set_xy(12 + label_w + 2, y0 + 1)
            self.set_font("Helvetica", "", 8.2)
            self.set_text_color(15, 23, 42)
            self.multi_cell(val_w - 4, 5, val_text)
            self.set_y(y0 + row_h)


def assemble_incident_bundle(
    db: Session,
    *,
    requesting_user: User,
    transaction_id: Optional[int] = None,
    tx_ref: Optional[str] = None,
    alert_id: Optional[int] = None,
    recipient_query: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Retrieve strictly authorized database records for an incident.
    Raises HTTP 422 with explicit missing_fields explanation if insufficient evidence exists.
    """
    tx: Optional[Transaction] = None
    alert: Optional[SecurityAlert] = None

    if transaction_id is not None:
        q = db.query(Transaction).filter(Transaction.id == transaction_id)
        if requesting_user.role != "admin":
            q = q.filter(Transaction.user_id == requesting_user.id)
        tx = q.first()

    if tx is None and tx_ref:
        q = db.query(Transaction).filter(Transaction.tx_ref == tx_ref.strip())
        if requesting_user.role != "admin":
            q = q.filter(Transaction.user_id == requesting_user.id)
        tx = q.first()

    if alert_id is not None:
        aq = db.query(SecurityAlert).filter(SecurityAlert.id == alert_id)
        if requesting_user.role != "admin":
            aq = aq.filter(SecurityAlert.user_id == requesting_user.id)
        alert = aq.first()
        if alert and alert.transaction_id and tx is None:
            tx = db.query(Transaction).filter(Transaction.id == alert.transaction_id).first()

    if tx is None and recipient_query:
        q = db.query(Transaction)
        if requesting_user.role != "admin":
            q = q.filter(Transaction.user_id == requesting_user.id)
        all_tx = q.order_by(Transaction.risk_score.desc(), Transaction.tx_timestamp.desc()).all()
        last4 = recipient_query.strip()[-4:]
        matches = [
            t
            for t in all_tx
            if (last4 and last4 in (t.recipient_account_masked or ""))
            or recipient_query.strip().lower() in (t.recipient_name or "").lower()
            or t.tx_ref.lower() == recipient_query.strip().lower()
        ]
        if matches:
            tx = matches[0]

    # Check ownership if resolved via alert/admin
    owner_user = requesting_user
    if tx is not None:
        if requesting_user.role != "admin" and tx.user_id != requesting_user.id:
            raise HTTPException(status_code=403, detail="Unauthorized access to another user's transaction.")
        owner_user = db.query(User).filter(User.id == tx.user_id).first() or requesting_user
    elif alert is not None:
        if requesting_user.role != "admin" and alert.user_id != requesting_user.id:
            raise HTTPException(status_code=403, detail="Unauthorized access to another user's security alert.")
        owner_user = db.query(User).filter(User.id == alert.user_id).first() or requesting_user

    if tx is None and alert is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": "Insufficient data to generate a Fraud Incident Report.",
                "missing_fields": [
                    "Authorized transaction record (Transaction ID / Reference)",
                    "Authorized security alert or risk assessment record",
                ],
            },
        )

    assessment: Optional[RiskAssessment] = None
    device: Optional[Device] = None
    related_alerts: List[SecurityAlert] = []
    related_txs: List[Transaction] = []

    if tx is not None:
        assessment = db.query(RiskAssessment).filter(RiskAssessment.transaction_id == tx.id).first()
        if tx.device_id:
            device = db.query(Device).filter(Device.id == tx.device_id).first()
        elif alert and alert.device_id:
            device = db.query(Device).filter(Device.id == alert.device_id).first()

        related_alerts = (
            db.query(SecurityAlert)
            .filter(SecurityAlert.user_id == owner_user.id, SecurityAlert.transaction_id == tx.id)
            .order_by(SecurityAlert.created_at.desc())
            .all()
        )
        # Also fetch recent transactions involving same recipient masked reference
        if tx.recipient_account_masked:
            related_txs = (
                db.query(Transaction)
                .filter(
                    Transaction.user_id == owner_user.id,
                    Transaction.recipient_account_masked == tx.recipient_account_masked,
                )
                .order_by(Transaction.tx_timestamp.desc())
                .limit(10)
                .all()
            )
    elif alert is not None:
        related_alerts = [alert]
        if alert.device_id:
            device = db.query(Device).filter(Device.id == alert.device_id).first()

    # Gather relevant audit logs for this user / transaction / alert
    audit_rows = (
        db.query(AuditLog)
        .filter(AuditLog.user_id == owner_user.id)
        .order_by(AuditLog.created_at.desc())
        .limit(12)
        .all()
    )

    # Uploaded statement artifact hashes if any exist for user
    artifacts = (
        db.query(ObjectArtifact)
        .filter(ObjectArtifact.user_id == owner_user.id)
        .order_by(ObjectArtifact.created_at.desc())
        .limit(5)
        .all()
    )

    incident_ref = tx.tx_ref if tx else f"ALERT-{alert.id}"
    risk_score = float(tx.risk_score if tx else (90.0 if alert.severity == "critical" else 65.0))
    risk_classification = classify_risk(risk_score)
    incident_status = tx.status if tx else f"Alert: {alert.status}"

    return {
        "owner_user": owner_user,
        "generated_by": requesting_user,
        "incident_ref": incident_ref,
        "transaction": tx,
        "assessment": assessment,
        "device": device,
        "primary_alert": alert or (related_alerts[0] if related_alerts else None),
        "related_alerts": related_alerts,
        "related_txs": related_txs,
        "audit_logs": audit_rows,
        "artifacts": artifacts,
        "risk_score": risk_score,
        "risk_classification": risk_classification,
        "incident_status": incident_status,
        "recipient_ref": recipient_query or (tx.recipient_account_masked if tx else None),
    }


def generate_fraud_incident_pdf_report(
    db: Session,
    *,
    requesting_user: User,
    transaction_id: Optional[int] = None,
    tx_ref: Optional[str] = None,
    alert_id: Optional[int] = None,
    recipient_query: Optional[str] = None,
) -> FraudIncidentReport:
    """
    Collect authorized records, construct a tamper-evident evidence manifest,
    render a formal multi-page PDF with fpdf2, store it persistently, and audit log it.
    """
    bundle = assemble_incident_bundle(
        db,
        requesting_user=requesting_user,
        transaction_id=transaction_id,
        tx_ref=tx_ref,
        alert_id=alert_id,
        recipient_query=recipient_query,
    )

    owner_user: User = bundle["owner_user"]
    tx: Optional[Transaction] = bundle["transaction"]
    ra: Optional[RiskAssessment] = bundle["assessment"]
    dev: Optional[Device] = bundle["device"]
    alerts: List[SecurityAlert] = bundle["related_alerts"]
    related_txs: List[Transaction] = bundle["related_txs"]
    audits: List[AuditLog] = bundle["audit_logs"]
    artifacts: List[ObjectArtifact] = bundle["artifacts"]
    now = datetime.now(timezone.utc)
    now_str = _utc_str(now)

    report_id = f"FSR-{now.strftime('%Y%m%d')}-{secrets.token_hex(4).upper()}"
    incident_ref = bundle["incident_ref"]
    risk_score = bundle["risk_score"]
    risk_class = bundle["risk_classification"]
    incident_status = bundle["incident_status"]

    # Build Tamper-Evident Evidence Manifest BEFORE rendering PDF so Manifest Hash appears inside PDF!
    evidence_records: List[Dict[str, Any]] = []
    if tx:
        evidence_records.append(
            {
                "evidence_id": f"EVD-TX-{tx.id}",
                "evidence_type": "Transaction Ledger Record",
                "original_ref": tx.tx_ref,
                "collected_at": _utc_str(tx.created_at or tx.tx_timestamp),
                "source": "FraudShield PostgreSQL/SQLite Transaction Table",
                "integrity": f"Source File SHA-256: {tx.source_file_hash}" if tx.source_file_hash else "System Timestamped DB Record",
            }
        )
    if ra:
        evidence_records.append(
            {
                "evidence_id": f"EVD-RA-{ra.id}",
                "evidence_type": "Automated Risk Assessment",
                "original_ref": f"RA-{ra.id} ({tx.tx_ref if tx else incident_ref})",
                "collected_at": _utc_str(ra.created_at),
                "source": "ML + Graph + Rule Risk Engine",
                "integrity": "System Timestamped Score Record",
            }
        )
    for al in alerts[:6]:
        evidence_records.append(
            {
                "evidence_id": f"EVD-AL-{al.id}",
                "evidence_type": f"Security Alert ({al.severity.upper()})",
                "original_ref": f"ALERT-{al.id}",
                "collected_at": _utc_str(al.created_at),
                "source": "FraudShield Real-Time Alert Engine",
                "integrity": "System Timestamped Alert Record",
            }
        )
    for au in audits[:6]:
        evidence_records.append(
            {
                "evidence_id": f"EVD-AU-{au.id}",
                "evidence_type": f"Audit Event ({au.action})",
                "original_ref": f"AUDIT-{au.id}",
                "collected_at": _utc_str(au.created_at),
                "source": "FraudShield Immutable Audit Trail",
                "integrity": "Actor & Timestamp Recorded",
            }
        )
    for art in artifacts[:3]:
        evidence_records.append(
            {
                "evidence_id": f"EVD-OBJ-{art.id}",
                "evidence_type": "Stored Statement / Artifact",
                "original_ref": art.original_filename,
                "collected_at": _utc_str(art.created_at),
                "source": f"Object Storage ({art.storage_backend})",
                "integrity": f"SHA-256: {art.sha256_hash[:24]}...",
            }
        )

    manifest_payload = {
        "report_id": report_id,
        "report_version": REPORT_VERSION,
        "incident_ref": incident_ref,
        "generated_at_utc": now.isoformat(),
        "evidence_count": len(evidence_records),
        "evidence_records": evidence_records,
    }
    manifest_canonical = json.dumps(manifest_payload, sort_keys=True, separators=(",", ":"))
    manifest_sha256 = hashlib.sha256(manifest_canonical.encode("utf-8")).hexdigest()
    manifest_payload["manifest_sha256"] = manifest_sha256

    # Parse indicators & feature attributions safely
    indicators: List[str] = []
    features: List[Dict[str, Any]] = []
    if ra:
        try:
            indicators = json.loads(ra.indicators_json or "[]")
        except Exception:
            indicators = []
        try:
            features = json.loads(ra.feature_explanations_json or "[]")
        except Exception:
            features = []

    # Build chronological Incident Timeline purely from real DB timestamps
    timeline: List[tuple[str, str, str]] = []
    if tx:
        timeline.append((_utc_str(tx.tx_timestamp), "Transaction Initiated", f"{tx.tx_ref} ({tx.currency} {tx.amount:,.2f} via {tx.tx_type})"))
        timeline.append((_utc_str(tx.created_at or tx.tx_timestamp), "Transaction Analyzed", f"Pipeline scored {tx.tx_ref} across Rules, ML, and Graph modules."))
    if ra:
        timeline.append((_utc_str(ra.created_at), "Risk Score Generated", f"Overall score {ra.overall_score:.1f}% ({risk_class}) - {ra.recommended_action}"))
    for al in reversed(alerts[:4]):
        timeline.append((_utc_str(al.created_at), "Security Alert Triggered", f"[{al.severity.upper()}] {al.title} (Status: {al.status})"))
    if ra and ra.human_decision:
        timeline.append((_utc_str(ra.created_at), "Review Decision Recorded", f"Decision: {ra.human_decision} (Reviewer: {ra.reviewed_by or 'Account Owner'})"))
    if tx and tx.auto_rejected_at:
        timeline.append((_utc_str(tx.auto_rejected_at), "Automatic Rejection Enforced", f"5-second Critical Risk deadline elapsed; status set to {tx.status}."))
    elif tx:
        timeline.append((_utc_str(tx.created_at or tx.tx_timestamp), "Recorded Transaction Outcome", f"Status in FraudShield: {tx.status}"))
    timeline.append((now_str, "Incident Report Generated", f"Report {report_id} compiled for authorized user."))

    # ==================== RENDER MULTI-PAGE PDF ====================
    pdf = _FraudIncidentPDF(report_id=report_id, incident_ref=incident_ref, generated_utc=now_str)
    pdf.add_page()

    # Confidentiality Banner
    pdf.set_fill_color(254, 242, 242) if risk_score >= 80 else pdf.set_fill_color(239, 246, 255)
    pdf.set_draw_color(220, 38, 38) if risk_score >= 80 else pdf.set_draw_color(59, 130, 246)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_text_color(153, 27, 27) if risk_score >= 80 else pdf.set_text_color(30, 64, 175)
    banner_msg = (
        f"CRITICAL RISK CLASSIFICATION ({risk_score:.1f}%) - Automated Critical Safeguards Triggered | Status: {incident_status}"
        if risk_score >= 80
        else f"RISK CLASSIFICATION: {risk_class.upper()} ({risk_score:.1f}%) | Status: {incident_status}"
    )
    pdf.cell(186, 7.5, _pdf_safe(banner_msg), border=1, fill=True, align="C", ln=1)
    pdf.ln(2)

    # A. Incident Summary
    pdf.section_heading("A. INCIDENT SUMMARY")
    sender_masked = mask_account(owner_user.user_code)
    provider_display = (
        f"{tx.source_institution} -> {tx.dest_institution or 'External Recipient'}"
        if tx
        else "Not Available"
    )
    pdf.kv_table([
        ("Incident Reference ID", incident_ref),
        ("Report ID / Version", f"{report_id} (v{REPORT_VERSION})"),
        ("Transaction ID", tx.tx_ref if tx else "Not Available"),
        ("Transaction Amount", f"{tx.currency} {tx.amount:,.2f}" if tx else "Not Available"),
        ("Transaction Date & Time", _utc_str(tx.tx_timestamp) if tx else "Not Available"),
        ("Transaction Type", tx.tx_type if tx else "Not Available"),
        ("Sender Reference (Masked)", f"{owner_user.full_name} ({sender_masked})"),
        ("Recipient Reference (Masked)", f"{tx.recipient_name} ({tx.recipient_account_masked})" if tx else "Not Available"),
        ("Financial Provider", provider_display),
        ("Incident Status", incident_status),
        ("Risk Score", f"{risk_score:.1f}% / 100%"),
        ("Risk Classification", f"{risk_class} (Policy: 0-79% Normal / Review, 80-100% Critical)"),
    ])

    # B. Fraud Detection Analysis
    pdf.section_heading("B. FRAUD DETECTION ANALYSIS")
    engine_attribution = (
        f"Deterministic Rule Engine ({ra.rule_score:.1f}) + Statistical/ML Risk Model ({ra.ml_score:.1f}) + Graph Network Analyzer ({ra.graph_score:.1f}); Rationale: {ra.agent_rationale}"
        if ra
        else "Automated Rule & Alert Trigger Evaluation (No standalone ML score breakdown stored)."
    )
    factor_summary = (
        "; ".join(f"{f.get('label', f.get('feature', 'Factor'))} (+{f.get('contribution_points', 0)} pts)" for f in features[:5])
        or ("No detailed factor breakdown recorded")
    )
    pdf.kv_table([
        ("Risk Score & Tier", f"{risk_score:.1f}% - {risk_class}"),
        ("Detection Reason", alerts[0].title if alerts else (indicators[0] if indicators else "Automated Transaction Risk Evaluation")),
        ("Suspicious Indicators", ", ".join(indicators) if indicators else ("Flagged alert signals present" if alerts else "None recorded")),
        ("Relevant Risk Factors", factor_summary),
        ("Analysis Engine & Attribution", engine_attribution),
        ("Recommended Security Action", ra.recommended_action if ra else "Verify transaction directly with your financial institution."),
    ])

    # C. Transaction & Technical Telemetry Information
    pdf.section_heading("C. TRANSACTION & DEVICE INFORMATION")
    loc_info = (
        f"{tx.location_label} (Approximate IP Geolocation - Lat {tx.latitude:.4f}, Lon {tx.longitude:.4f})"
        if tx and tx.location_label and tx.latitude is not None and tx.longitude is not None
        else (tx.location_label if tx and tx.location_label else "Not Available")
    )
    dev_details = (
        f"{dev.device_name} | OS: {dev.os} | Browser: {dev.browser} | Trust: {dev.trust_status}"
        if dev
        else (tx.device_label if tx else "Not Available")
    )
    pdf.kv_table([
        ("Transaction Reference", tx.tx_ref if tx else "Not Available"),
        ("Transaction Amount", f"{tx.currency} {tx.amount:,.2f}" if tx else "Not Available"),
        ("Transaction Timestamp", _utc_str(tx.tx_timestamp) if tx else "Not Available"),
        ("Transaction Channel", f"{tx.tx_type} ({tx.source_institution})" if tx else "Not Available"),
        ("Device Type", dev.device_model if dev else ("Recorded Device" if tx else "Not Available")),
        ("Available Device Information", dev_details),
        ("IP Address (If Recorded)", (tx.ip_address if tx and tx.ip_address else "Not Available")),
        ("Location & Accuracy Notice", loc_info),
        ("Transaction Status", tx.status if tx else "Not Available"),
    ])

    # D. Evidence Records Table
    pdf.section_heading("D. EVIDENCE RECORDS & INTEGRITY MANIFEST")
    col_w = [26, 38, 34, 34, 28, 26]
    headers = ["Evidence ID", "Type", "Record Ref", "Collected (UTC)", "Source", "Integrity"]
    if pdf.get_y() > 250:
        pdf.add_page()
    pdf.set_fill_color(17, 24, 39)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 7.2)
    for w, h in zip(col_w, headers):
        pdf.cell(w, 6.5, h, border=1, fill=True)
    pdf.ln()

    for ev in evidence_records:
        vals = [
            _pdf_safe(ev["evidence_id"]),
            _pdf_safe(ev["evidence_type"]),
            _pdf_safe(ev["original_ref"]),
            _pdf_safe(ev["collected_at"]),
            _pdf_safe(ev["source"]),
            _pdf_safe(ev["integrity"]),
        ]
        max_lines = 1
        for w, v in zip(col_w, vals):
            lines = self_lines = len(pdf.multi_cell(w - 1.5, 4.2, v, dry_run=True, output="LINES"))
            if self_lines > max_lines:
                max_lines = lines
        row_h = max(6.0, max_lines * 4.2 + 1.5)
        if pdf.get_y() + row_h > 272:
            pdf.add_page()
            pdf.set_fill_color(17, 24, 39)
            pdf.set_text_color(255, 255, 255)
            pdf.set_font("Helvetica", "B", 7.2)
            for w, h in zip(col_w, headers):
                pdf.cell(w, 6.5, h, border=1, fill=True)
            pdf.ln()

        y0 = pdf.get_y()
        x0 = 12.0
        pdf.set_font("Helvetica", "", 6.8)
        pdf.set_text_color(15, 23, 42)
        for w, v in zip(col_w, vals):
            pdf.set_draw_color(226, 232, 240)
            pdf.rect(x0, y0, w, row_h, style="D")
            pdf.set_xy(x0 + 0.8, y0 + 0.8)
            pdf.multi_cell(w - 1.6, 4.0, v)
            x0 += w
        pdf.set_y(y0 + row_h)

    if len(related_txs) > 1:
        pdf.ln(2)
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(186, 5, _pdf_safe(f"Related Authorized Transactions Involving Recipient ({len(related_txs)} record(s)):"), ln=1)
        pdf.set_font("Helvetica", "", 7.5)
        pdf.set_text_color(30, 41, 59)
        for rtx in related_txs[:6]:
            pdf.cell(
                186,
                4.5,
                _pdf_safe(f"* {rtx.tx_ref} | {_utc_str(rtx.tx_timestamp)} | {rtx.currency} {rtx.amount:,.2f} | Score {rtx.risk_score:.0f}% | {rtx.status}"),
                ln=1,
            )

    # E. Incident Timeline
    pdf.section_heading("E. CHRONOLOGICAL INCIDENT TIMELINE")
    for ts_label, stage, desc in timeline:
        line_txt = _pdf_safe(f"[{ts_label}]  {stage}: {desc}")
        lines = len(pdf.multi_cell(182, 4.6, line_txt, dry_run=True, output="LINES"))
        rh = max(5.5, lines * 4.6 + 1)
        if pdf.get_y() + rh > 272:
            pdf.add_page()
        pdf.set_font("Helvetica", "", 7.8)
        pdf.set_text_color(15, 23, 42)
        pdf.set_x(13)
        pdf.multi_cell(184, 4.6, line_txt)

    # F. Final Security Assessment
    pdf.section_heading("F. FINAL SECURITY ASSESSMENT & BOUNDARY NOTICE")
    system_actions = (
        "Critical Risk automatic rejection safeguard enforced (80-100% policy)."
        if tx and tx.status == "Auto-Rejected"
        else ("Flagged for user confirmation / review workflow inside FraudShield." if risk_score >= 31 else "Logged under standard FraudShield risk monitoring.")
    )
    human_dec = (
        f"{ra.human_decision} (Recorded by {ra.reviewed_by or owner_user.email})"
        if ra and ra.human_decision
        else "No manual reviewer override recorded yet."
    )
    pdf.kv_table([
        ("Final Recorded Status", incident_status),
        ("Actions Taken by FraudShield", system_actions),
        ("User / Admin Decision", human_dec),
        ("System vs Bank Action Distinction", "FraudShield records automated security assessments and user alerts inside this platform. FraudShield does NOT independently reverse settled inter-bank or MFS transfers unless confirmed via an authorized provider API."),
        ("Recommended Next Steps", "Preserve original bank/MFS transaction receipts, screenshots, and this PDF report ID; contact your financial provider's official fraud desk and relevant authorities if unauthorized activity occurred."),
        ("Important Limitations", "Automated risk scores and IP geolocation estimates represent statistical indicators rather than conclusive proof of identity or criminal intent."),
    ])

    # G. Legal Disclaimer & Evidence Integrity Proof
    pdf.section_heading("G. LEGAL & EVIDENCE DISCLAIMER / INTEGRITY METADATA")
    pdf.set_fill_color(248, 250, 252)
    pdf.set_draw_color(203, 213, 225)
    pdf.set_font("Helvetica", "", 7.8)
    pdf.set_text_color(51, 65, 85)
    if pdf.get_y() > 242:
        pdf.add_page()
    pdf.multi_cell(186, 4.5, _pdf_safe(LEGAL_DISCLAIMER), border=1, fill=True)
    pdf.ln(1.5)
    pdf.kv_table([
        ("Report Version", REPORT_VERSION),
        ("Evidence Manifest SHA-256", manifest_sha256),
        ("File Integrity Note", "The final PDF file SHA-256 is stored securely on the FraudShield backend and served via X-Report-SHA256 / Verify API to detect file tampering. SHA-256 verifies file integrity and is not a legal cryptographic digital signature."),
    ])

    pdf_bytes = bytes(pdf.output())
    pdf_sha256 = hashlib.sha256(pdf_bytes).hexdigest()

    # Persist PDF in Object Storage (S3/R2 when configured, local object store, plus production DB fallback)
    object_key = f"reports/{report_id}.pdf"
    backend_used, bucket_name = put_raw_object(object_key, pdf_bytes, "application/pdf")

    settings = get_settings()
    if backend_used != "s3_r2" and settings.ENVIRONMENT.lower() == "production":
        db.add(IncidentReportBlob(user_id=owner_user.id, report_id=report_id, data=pdf_bytes))

    db.add(
        ObjectArtifact(
            user_id=owner_user.id,
            object_key=object_key,
            original_filename=f"FraudShield_Report_{report_id}.pdf",
            content_type="application/pdf",
            byte_size=len(pdf_bytes),
            sha256_hash=pdf_sha256,
            storage_backend=backend_used,
            bucket=bucket_name[:128],
        )
    )

    summary_payload = {
        "incident_ref": incident_ref,
        "tx_ref": tx.tx_ref if tx else None,
        "amount": tx.amount if tx else None,
        "currency": tx.currency if tx else None,
        "recipient_masked": tx.recipient_account_masked if tx else bundle.get("recipient_ref"),
        "storage_backend": backend_used,
        "manifest_sha256": manifest_sha256,
    }

    report_row = FraudIncidentReport(
        user_id=owner_user.id,
        report_id=report_id,
        incident_ref=incident_ref,
        transaction_id=tx.id if tx else None,
        alert_id=bundle["primary_alert"].id if bundle["primary_alert"] else None,
        recipient_ref=bundle.get("recipient_ref"),
        report_version=REPORT_VERSION,
        risk_score=risk_score,
        risk_classification=risk_class,
        incident_status=incident_status,
        report_status="Generated",
        pdf_object_key=object_key,
        pdf_sha256=pdf_sha256,
        pdf_byte_size=len(pdf_bytes),
        manifest_json=json.dumps(manifest_payload),
        summary_json=json.dumps(summary_payload),
    )
    db.add(report_row)
    db.commit()
    db.refresh(report_row)
    return report_row


def load_report_pdf_bytes(db: Session, report: FraudIncidentReport) -> Optional[bytes]:
    """Retrieve stored PDF bytes securely for download & live SHA-256 verification."""
    artifact = (
        db.query(ObjectArtifact)
        .filter(ObjectArtifact.object_key == report.pdf_object_key)
        .first()
    )
    backend = artifact.storage_backend if artifact else "local_object_store"
    raw = get_raw_object(report.pdf_object_key, storage_backend=backend)
    if raw is not None:
        return raw

    blob = (
        db.query(IncidentReportBlob)
        .filter(IncidentReportBlob.report_id == report.report_id)
        .first()
    )
    if blob is not None:
        return bytes(blob.data)
    return None
