import csv
import html as html_lib
import io
import json
import secrets
import time
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy.orm import Session
import yaml

from app.agents.orchestrator import run_agentic_decision_workflow
from app.api.deps import get_current_user, verify_csrf_if_cookie_auth, write_audit_log
from app.core.config import get_settings
from app.core.security import mask_account
from app.db.database import get_db
from app.graph.network_analyzer import analyze_transaction_graph
from app.ingestion.binary_formats import serialize_transactions_avro, serialize_transactions_protobuf
from app.ingestion.statement_parser import (
    parse_avro_statement,
    parse_csv_statement,
    parse_html_statement,
    parse_image_statement,
    parse_jsonl_statement,
    parse_markdown_statement,
    parse_pdf_statement,
    parse_protobuf_statement,
    parse_xlsx_statement,
    parse_xml_statement,
    parse_yaml_statement,
    validate_upload_file,
)
from app.ml.risk_engine import (
    AUTO_REJECT_DELAY_SECONDS,
    CRITICAL_RISK_THRESHOLD,
    classify_risk,
    classify_risk_decision,
    score_transaction,
)
from app.models.models import Device, IPIntelligence, RiskAssessment, SecurityAlert, Transaction, User
from app.schemas.schemas import HumanDecisionRequest, TierDecisionRequest, TransactionCreateRequest
from app.services.automation_dispatcher import dispatch_fraud_workflow_event
from app.services.nosql_store import insert_nosql_document
from app.services.object_store import store_object_artifact
from app.services.transaction_lifecycle import emit_notification, enforce_expired_critical_transactions

router = APIRouter(prefix="/transactions", tags=["Transaction History"])
settings = get_settings()


def _normalize_dt(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _apply_filters(
    db: Session,
    user: User,
    range_filter: str,
    search: Optional[str],
    institution: Optional[str],
    status_filter: Optional[str],
    risk_level: Optional[str],
    min_amount: Optional[float],
    max_amount: Optional[float],
    sort_by: str,
    sort_dir: str,
) -> List[Transaction]:
    query = db.query(Transaction).filter(Transaction.user_id == user.id)
    now = datetime.now(timezone.utc)

    if range_filter == "7d":
        query = query.filter(Transaction.tx_timestamp >= now - timedelta(days=7))
    elif range_filter == "30d":
        query = query.filter(Transaction.tx_timestamp >= now - timedelta(days=30))

    if institution:
        inst_like = f"%{institution.strip()}%"
        query = query.filter(
            (Transaction.source_institution.ilike(inst_like))
            | (Transaction.dest_institution.ilike(inst_like))
        )
    if status_filter:
        query = query.filter(Transaction.status == status_filter)
    if risk_level:
        query = query.filter(Transaction.risk_level == risk_level)
    if min_amount is not None:
        query = query.filter(Transaction.amount >= min_amount)
    if max_amount is not None:
        query = query.filter(Transaction.amount <= max_amount)

    if search:
        s = f"%{search.strip()}%"
        query = query.filter(
            (Transaction.tx_ref.ilike(s))
            | (Transaction.recipient_name.ilike(s))
            | (Transaction.sender_name.ilike(s))
            | (Transaction.source_institution.ilike(s))
            | (Transaction.tx_type.ilike(s))
        )

    sort_col = {
        "amount": Transaction.amount,
        "risk_score": Transaction.risk_score,
        "tx_timestamp": Transaction.tx_timestamp,
        "status": Transaction.status,
    }.get(sort_by, Transaction.tx_timestamp)

    query = query.order_by(sort_col.asc() if sort_dir == "asc" else sort_col.desc())
    return query.all()


def _classify_tier(score: float) -> tuple[str, int, str]:
    """Central two-level risk routing (0–79% Normal / Review Risk, 80–100% Critical Risk 5s auto-reject)."""
    d = classify_risk_decision(score)
    return d["tier"], d["tier_number"], d["initial_status"]


def _serialize_tx(tx: Transaction, include_assessment: bool = False, device_obj: Optional[Device] = None) -> dict:
    ts = _normalize_dt(tx.tx_timestamp)
    tier_code, tier_num, _ = _classify_tier(tx.risk_score)
    deadline_iso = _normalize_dt(tx.auto_reject_deadline).isoformat() if tx.auto_reject_deadline else None
    rejected_iso = _normalize_dt(tx.auto_rejected_at).isoformat() if tx.auto_rejected_at else None
    out = {
        "id": tx.id,
        "tx_ref": tx.tx_ref,
        "tx_timestamp": ts.isoformat(),
        "date": ts.strftime("%Y-%m-%d"),
        "time": ts.strftime("%H:%M:%S UTC"),
        "amount": tx.amount,
        "currency": tx.currency,
        "tx_type": tx.tx_type,
        "sender_name": tx.sender_name,
        "recipient_name": tx.recipient_name,
        "recipient_account_masked": tx.recipient_account_masked,
        "source_institution": tx.source_institution,
        "dest_institution": tx.dest_institution or "N/A",
        "status": tx.status,
        "device_label": tx.device_label,
        "ip_address": tx.ip_address or "Not Available",
        "location_label": tx.location_label or "Not Available",
        "latitude": tx.latitude,
        "longitude": tx.longitude,
        "risk_score": tx.risk_score,
        "risk_level": classify_risk(tx.risk_score),
        "risk_category": classify_risk(tx.risk_score),
        "tier": tier_code,
        "tier_number": tier_num,
        "auto_reject_deadline": deadline_iso,
        "auto_rejected_at": rejected_iso,
        "is_demo_data": tx.is_demo_data,
        "forensics": {
            "device_model": device_obj.device_model if device_obj else "Web Client",
            "os": device_obj.os if device_obj else "Unknown",
            "browser": device_obj.browser if device_obj else "Unknown",
            "sim_operator": device_obj.sim_operator if (device_obj and device_obj.sim_operator) else "Not Available",
            "phone_masked": device_obj.phone_masked if (device_obj and device_obj.phone_masked) else "Not Available",
            "battery_pct": f"{device_obj.battery_pct}%" if (device_obj and device_obj.battery_pct is not None) else "Not Available",
        },
    }
    if include_assessment and tx.assessment:
        a = tx.assessment
        out["assessment"] = {
            "overall_score": a.overall_score,
            "risk_level": a.risk_level,
            "ml_score": a.ml_score,
            "graph_score": a.graph_score,
            "rule_score": a.rule_score,
            "indicators": json.loads(a.indicators_json or "[]"),
            "feature_explanations": json.loads(a.feature_explanations_json or "[]"),
            "recommended_action": a.recommended_action,
            "agent_rationale": a.agent_rationale,
            "human_decision": a.human_decision,
            "reviewed_by": a.reviewed_by,
        }
    return out


def _compute_analytics(items: List[Transaction]) -> dict:
    total = len(items)
    total_vol = round(sum(t.amount for t in items), 2)
    successful = sum(1 for t in items if t.status in ("Completed", "Approved by User"))
    failed = sum(1 for t in items if t.status in ("Failed", "Auto-Rejected", "Rejected by User"))
    suspicious = sum(
        1
        for t in items
        if t.risk_score >= CRITICAL_RISK_THRESHOLD
        or t.status in ("Flagged", "Pending Auto-Rejection", "Auto-Rejected")
    )
    avg_amt = round(total_vol / total, 2) if total else 0.0

    daily_map = defaultdict(lambda: {"date": "", "count": 0, "volume": 0.0, "suspicious": 0})
    for t in items:
        d = _normalize_dt(t.tx_timestamp).strftime("%Y-%m-%d")
        daily_map[d]["date"] = d
        daily_map[d]["count"] += 1
        daily_map[d]["volume"] = round(daily_map[d]["volume"] + t.amount, 2)
        if t.risk_score >= CRITICAL_RISK_THRESHOLD:
            daily_map[d]["suspicious"] += 1

    daily_series = [daily_map[k] for k in sorted(daily_map.keys())]
    return {
        "total_transactions": total,
        "total_volume": total_vol,
        "successful_transactions": successful,
        "failed_transactions": failed,
        "suspicious_transactions": suspicious,
        "average_amount": avg_amt,
        "daily_series": daily_series,
    }


def _evaluate_and_store_tx(
    db: Session,
    *,
    user: User,
    tx_ref: str,
    tx_timestamp: datetime,
    amount: float,
    currency: str,
    tx_type: str,
    sender_name: str,
    recipient_name: str,
    recipient_account_raw: str,
    source_institution: str,
    dest_institution: Optional[str],
    status_val: str,
    ip_address: Optional[str],
    location_label: Optional[str],
    latitude: Optional[float],
    longitude: Optional[float],
    is_demo_data: bool,
    source_file_hash: Optional[str] = None,
    simulated_risk_score: Optional[float] = None,
) -> tuple[Transaction, Optional[Device]]:
    existing_txs = db.query(Transaction).filter(Transaction.user_id == user.id).all()
    devices = db.query(Device).filter(Device.user_id == user.id).all()
    hist_amounts = [t.amount for t in existing_txs]
    hist_recipients = [t.recipient_account_masked for t in existing_txs]

    recent_1h = sum(
        1
        for t in existing_txs
        if abs((_normalize_dt(tx_timestamp) - _normalize_dt(t.tx_timestamp)).total_seconds()) <= 3600
    ) + 1

    ip_intel = db.query(IPIntelligence).filter(IPIntelligence.ip_address == ip_address).first() if ip_address else None
    ip_risk = float(ip_intel.risk_score) if ip_intel else 15.0

    # Pick most relevant device (suspicious for high-risk IP if available, else primary)
    matched_device = None
    if ip_risk >= 70:
        matched_device = next((d for d in devices if d.trust_status in ("suspicious", "blocked")), None)
    if not matched_device and devices:
        matched_device = devices[0]

    dev_trust = matched_device.trust_status if matched_device else "unverified"
    is_new_dev = matched_device.is_new_device if matched_device else True

    rec_masked = mask_account(recipient_account_raw)
    ml_res = score_transaction(
        amount=amount,
        tx_type=tx_type,
        tx_timestamp=tx_timestamp,
        recipient_account_masked=rec_masked,
        historical_amounts=hist_amounts,
        historical_recipients=hist_recipients,
        recent_tx_count_1h=recent_1h,
        device_trust_status=dev_trust,
        is_new_device=is_new_dev,
        ip_risk_score=ip_risk,
        location_label=location_label,
    )

    graph_res = analyze_transaction_graph(existing_txs, devices)
    agent_res = run_agentic_decision_workflow(
        ml_score=ml_res["ml_score"],
        graph_score=graph_res["graph_score"],
        ip_risk_score=ip_risk,
        device_trust_status=dev_trust,
        amount=amount,
        feature_explanations=ml_res["feature_explanations"],
    )

    effective_score = round(float(simulated_risk_score), 1) if simulated_risk_score is not None else agent_res["overall_score"]
    effective_level = classify_risk(effective_score)
    tier_code, _tier_num, tier_status = _classify_tier(effective_score)

    final_status = status_val
    auto_reject_deadline = None
    if simulated_risk_score is not None or status_val in ("Completed", "Processing"):
        final_status = tier_status
    if effective_score >= CRITICAL_RISK_THRESHOLD and final_status == "Pending Auto-Rejection":
        auto_reject_deadline = _normalize_dt(tx_timestamp) + timedelta(seconds=AUTO_REJECT_DELAY_SECONDS)

    tx = Transaction(
        user_id=user.id,
        device_id=matched_device.id if matched_device else None,
        tx_ref=tx_ref,
        tx_timestamp=tx_timestamp,
        amount=amount,
        currency=currency,
        tx_type=tx_type,
        sender_name=sender_name,
        recipient_name=recipient_name,
        recipient_account_masked=rec_masked,
        source_institution=source_institution,
        dest_institution=dest_institution,
        status=final_status,
        device_label=matched_device.device_name if matched_device else "Web Browser",
        ip_address=ip_address,
        location_label=location_label,
        latitude=latitude or (ip_intel.latitude if ip_intel else None),
        longitude=longitude or (ip_intel.longitude if ip_intel else None),
        risk_score=effective_score,
        risk_level=effective_level,
        auto_reject_deadline=auto_reject_deadline,
        is_demo_data=is_demo_data,
        source_file_hash=source_file_hash,
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)

    rec_action = (
        "Normal / Review Workflow"
        if tier_code == "NORMAL_REVIEW"
        else "Critical Alert & 5s Automatic Rejection"
    )

    db.add(
        RiskAssessment(
            transaction_id=tx.id,
            user_id=user.id,
            ip_address=ip_address,
            overall_score=effective_score,
            risk_level=effective_level,
            ml_score=agent_res["ml_score"],
            graph_score=agent_res["graph_score"],
            rule_score=agent_res["rule_score"],
            indicators_json=json.dumps([f["label"] for f in ml_res["feature_explanations"] if f["severity"] != "low"]),
            feature_explanations_json=json.dumps(ml_res["feature_explanations"]),
            recommended_action=rec_action,
            agent_rationale=agent_res["agent_rationale"],
        )
    )
    if effective_score >= CRITICAL_RISK_THRESHOLD:
        db.add(
            SecurityAlert(
                user_id=user.id,
                transaction_id=tx.id,
                device_id=matched_device.id if matched_device else None,
                severity="critical",
                title=f"CRITICAL FRAUD ALERT — Pending 5s Auto-Rejection ({tx.tx_ref})",
                description=(
                    f"Suspicious critical-risk transfer ({effective_score:.0f}%) from IP "
                    f"{ip_address or 'Unknown'} detected. Automatic rejection in 5 seconds."
                ),
                status="open",
                is_demo_data=is_demo_data,
            )
        )
    db.commit()
    db.refresh(tx)

    if effective_score >= CRITICAL_RISK_THRESHOLD:
        emit_notification(
            db,
            user_id=user.id,
            category="critical_risk",
            severity="critical",
            title=f"FraudShield Critical Alert ({effective_score:.0f}% Risk)",
            message=(
                f"Suspicious transaction {tx.tx_ref} ({currency} {amount:,.2f} to {recipient_name}) "
                f"detected! Automatic rejection initiated (5s countdown)."
            ),
            transaction_id=tx.id,
            tx_ref=tx.tx_ref,
            event_type="critical_alert",
            risk_score=effective_score,
            risk_category=effective_level,
            transaction_amount=amount,
            currency=currency,
            transaction_status="Automatic Rejection Initiated",
            dedupe_key=f"tx:{tx.id}:critical_alert",
            force_transaction_lifecycle=True,
        )
        dispatch_fraud_workflow_event(
            event_type="critical_alert",
            tx_ref=tx.tx_ref,
            amount=amount,
            currency=currency,
            risk_score=effective_score,
            risk_category=effective_level,
            transaction_status="Automatic Rejection Initiated",
            source_institution=tx.source_institution,
            recipient_masked=tx.recipient_account_masked,
        )
    else:
        emit_notification(
            db,
            user_id=user.id,
            category="tx_review",
            severity="info",
            title=f"FinSphere AI – Transaction Update ({tx.tx_ref})",
            message=(
                f"Transaction detected: {currency} {amount:,.2f} to {recipient_name} · "
                f"Risk {effective_score:.0f}% ({effective_level}) · Status: {tx.status}"
            ),
            transaction_id=tx.id,
            tx_ref=tx.tx_ref,
            event_type="tx_processing",
            risk_score=effective_score,
            risk_category=effective_level,
            transaction_amount=amount,
            currency=currency,
            transaction_status=tx.status,
            dedupe_key=f"tx:{tx.id}:tx_processing",
            force_transaction_lifecycle=True,
        )

    insert_nosql_document(
        "fraud_telemetry",
        {
            "user_id": user.id,
            "tx_ref": tx.tx_ref,
            "amount": amount,
            "currency": currency,
            "risk_score": effective_score,
            "risk_level": effective_level,
            "ml_score": agent_res["ml_score"],
            "graph_score": agent_res["graph_score"],
            "rule_score": agent_res["rule_score"],
            "workflow_trace": agent_res.get("workflow_trace", []),
            "source_institution": tx.source_institution,
            "recipient_masked": tx.recipient_account_masked,
            "ip_address": ip_address,
            "is_demo_data": is_demo_data,
        },
    )

    return tx, matched_device


@router.get("")
def list_transactions(
    range: str = Query(default="all", pattern="^(7d|30d|all)$"),
    search: Optional[str] = Query(default=None),
    institution: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    risk_level: Optional[str] = Query(default=None),
    min_amount: Optional[float] = Query(default=None),
    max_amount: Optional[float] = Query(default=None),
    sort_by: str = Query(default="tx_timestamp"),
    sort_dir: str = Query(default="desc", pattern="^(asc|desc)$"),
    limit: Optional[int] = Query(default=None, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    enforce_expired_critical_transactions(db, user_id=user.id)
    items = _apply_filters(
        db,
        user,
        range,
        search,
        institution,
        status,
        risk_level,
        min_amount,
        max_amount,
        sort_by,
        sort_dir,
    )
    paged = items[offset : offset + limit] if limit is not None else items[offset:]
    return {
        "range": range,
        "total": len(items),
        "analytics": _compute_analytics(items),
        "items": [_serialize_tx(t) for t in paged],
    }


def _csv_safe_cell(val: object) -> object:
    """Neutralize CSV/spreadsheet formula injection prefixes (=, +, -, @, tab, CR)."""
    if isinstance(val, str) and val and val[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{val}"
    return val


@router.get("/export/csv")
def export_transactions_csv(
    range: str = Query(default="all", pattern="^(7d|30d|all)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = _apply_filters(db, user, range, None, None, None, None, None, None, "tx_timestamp", "desc")
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Transaction ID",
        "Date",
        "Time",
        "Amount",
        "Currency",
        "Type",
        "Sender",
        "Recipient",
        "Recipient Account",
        "Source Institution",
        "Destination Institution",
        "Status",
        "Device",
        "IP Address",
        "Location",
        "Risk Score",
        "Risk Level",
        "Data Origin",
    ])
    for t in items:
        ts = _normalize_dt(t.tx_timestamp)
        writer.writerow([
            _csv_safe_cell(t.tx_ref),
            ts.strftime("%Y-%m-%d"),
            ts.strftime("%H:%M:%S UTC"),
            t.amount,
            _csv_safe_cell(t.currency),
            _csv_safe_cell(t.tx_type),
            _csv_safe_cell(t.sender_name),
            _csv_safe_cell(t.recipient_name),
            _csv_safe_cell(t.recipient_account_masked),
            _csv_safe_cell(t.source_institution),
            _csv_safe_cell(t.dest_institution or "N/A"),
            _csv_safe_cell(t.status),
            _csv_safe_cell(t.device_label),
            _csv_safe_cell(t.ip_address or "Not Available"),
            _csv_safe_cell(t.location_label or "Not Available"),
            t.risk_score,
            _csv_safe_cell(t.risk_level),
            "DEMO DATA" if t.is_demo_data else "USER IMPORTED",
        ])

    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="fraudshield_statement_{range}.csv"'},
    )


def _build_simple_pdf(lines: List[str]) -> bytes:
    """Generate a valid minimal PDF 1.4 statement document without external native binaries."""
    escaped = [
        line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")[:95]
        for line in lines[:45]
    ]
    stream_lines = ["BT", "/F1 10 Tf", "40 770 Td", "14 TL"]
    for idx, line in enumerate(escaped):
        if idx == 0:
            stream_lines.append(f"({line}) Tj")
        else:
            stream_lines.append(f"T* ({line}) Tj")
    stream_lines.append("ET")
    stream_bytes = "\n".join(stream_lines).encode("latin-1", errors="replace")

    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream_bytes)} >> stream\n".encode("ascii") + stream_bytes + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Courier >> endobj\n",
    ]
    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(buf.tell())
        buf.write(obj)
    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.write(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return buf.getvalue()


@router.get("/export/pdf")
def export_transactions_pdf(
    range: str = Query(default="all", pattern="^(7d|30d|all)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = _apply_filters(db, user, range, None, None, None, None, None, None, "tx_timestamp", "desc")
    analytics = _compute_analytics(items)
    lines = [
        "FinSphere AI - FraudShield Statement Export",
        f"Account Holder: {user.full_name} ({user.user_code}) | Filter: {range.upper()}",
        f"Total Tx: {analytics['total_transactions']} | Volume: BDT {analytics['total_volume']:,.2f} | Flagged: {analytics['suspicious_transactions']}",
        "-" * 90,
        "REF            DATE        AMOUNT (BDT)  SOURCE        RECIPIENT          RISK",
        "-" * 90,
    ]
    for t in items[:38]:
        ts = _normalize_dt(t.tx_timestamp).strftime("%Y-%m-%d")
        lines.append(
            f"{t.tx_ref[:13]:<14} {ts}  {t.amount:>11,.2f}  {t.source_institution[:12]:<13} {t.recipient_name[:17]:<18} {t.risk_score:>4.0f} ({t.risk_level.split()[0]})"
        )
    pdf_bytes = _build_simple_pdf(lines)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="fraudshield_statement_{range}.pdf"'},
    )


def _export_records(items: List[Transaction]) -> List[dict]:
    """Serialize transaction ORM models into a normalized dictionary list for structured exports."""
    rows = []
    for t in items:
        rows.append(
            {
                "tx_ref": t.tx_ref,
                "tx_timestamp": _normalize_dt(t.tx_timestamp).isoformat(),
                "amount": t.amount,
                "currency": t.currency,
                "tx_type": t.tx_type,
                "sender_name": t.sender_name,
                "recipient_name": t.recipient_name,
                "recipient_account": t.recipient_account_masked,
                "source_institution": t.source_institution,
                "dest_institution": t.dest_institution,
                "status": t.status,
                "device": t.device_label,
                "ip_address": t.ip_address,
                "location_label": t.location_label,
                "risk_score": t.risk_score,
                "risk_level": t.risk_level,
                "data_origin": "DEMO DATA" if t.is_demo_data else "USER IMPORTED",
            }
        )
    return rows


@router.get("/export/jsonl")
def export_transactions_jsonl(
    range: str = Query(default="all", pattern="^(7d|30d|all)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = _apply_filters(db, user, range, None, None, None, None, None, None, "tx_timestamp", "desc")
    lines = [json.dumps(rec, ensure_ascii=False) for rec in _export_records(items)]
    return Response(
        content="\n".join(lines) + ("\n" if lines else ""),
        media_type="application/x-ndjson",
        headers={"Content-Disposition": f'attachment; filename="fraudshield_statement_{range}.jsonl"'},
    )


@router.get("/export/yaml")
def export_transactions_yaml(
    range: str = Query(default="all", pattern="^(7d|30d|all)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = _apply_filters(db, user, range, None, None, None, None, None, None, "tx_timestamp", "desc")
    payload = {
        "platform": "FinSphere AI - FraudShield",
        "range": range,
        "account_holder": user.full_name,
        "transactions": _export_records(items),
    }
    return Response(
        content=yaml.safe_dump(payload, sort_keys=False, allow_unicode=True),
        media_type="application/yaml; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="fraudshield_statement_{range}.yaml"'},
    )


@router.get("/export/xml")
def export_transactions_xml(
    range: str = Query(default="all", pattern="^(7d|30d|all)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = _apply_filters(db, user, range, None, None, None, None, None, None, "tx_timestamp", "desc")
    root = ET.Element("finsphere_statement", {"range": range, "holder": user.user_code})
    for rec in _export_records(items):
        tx_el = ET.SubElement(root, "transaction")
        for key, val in rec.items():
            child = ET.SubElement(tx_el, key)
            child.text = "" if val is None else str(val)
    ET.indent(root, space="  ")
    xml_bytes = b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="utf-8")
    return Response(
        content=xml_bytes,
        media_type="application/xml; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="fraudshield_statement_{range}.xml"'},
    )


@router.get("/export/html")
def export_transactions_html(
    range: str = Query(default="all", pattern="^(7d|30d|all)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = _apply_filters(db, user, range, None, None, None, None, None, None, "tx_timestamp", "desc")
    analytics = _compute_analytics(items)
    rows_html = []
    for t in items:
        ts = _normalize_dt(t.tx_timestamp).strftime("%Y-%m-%d %H:%M")
        tier = "Critical Risk" if t.risk_score >= CRITICAL_RISK_THRESHOLD else "Normal / Review Risk"
        badge_cls = "crit" if t.risk_score >= CRITICAL_RISK_THRESHOLD else "norm"
        rows_html.append(
            "<tr>"
            f"<td>{html_lib.escape(t.tx_ref)}</td>"
            f"<td>{ts}</td>"
            f"<td>{html_lib.escape(t.currency)} {t.amount:,.2f}</td>"
            f"<td>{html_lib.escape(t.tx_type)}</td>"
            f"<td>{html_lib.escape(t.source_institution)}</td>"
            f"<td>{html_lib.escape(t.recipient_name)}</td>"
            f"<td><span class='{badge_cls}'>{t.risk_score:.0f}% ({tier})</span></td>"
            f"<td>{html_lib.escape(t.status)}</td>"
            "</tr>"
        )
    doc = (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'/>"
        "<title>FinSphere AI FraudShield Report</title>"
        "<style>body{font-family:Segoe UI,Arial,sans-serif;background:#080d1a;color:#e2e8f0;padding:24px}"
        "table{width:100%;border-collapse:collapse;margin-top:16px;font-size:13px}"
        "th,td{border:1px solid #1e293b;padding:8px 10px;text-align:left}"
        "th{background:#0f172a;color:#93c5fd}.crit{color:#f87171;font-weight:700}.norm{color:#34d399}</style></head><body>"
        f"<h1>FinSphere AI — FraudShield Investigation Report</h1>"
        f"<p>Holder: {html_lib.escape(user.full_name)} ({html_lib.escape(user.user_code)}) | Range: {html_lib.escape(range.upper())} | "
        f"Total Tx: {analytics['total_transactions']} | Volume: BDT {analytics['total_volume']:,.2f}</p>"
        "<table><thead><tr><th>Tx Ref</th><th>Date (UTC)</th><th>Amount</th><th>Type</th>"
        "<th>Source</th><th>Recipient</th><th>Risk</th><th>Status</th></tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody></table></body></html>"
    )
    return Response(
        content=doc,
        media_type="text/html; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="fraudshield_statement_{range}.html"'},
    )


@router.get("/export/avro")
def export_transactions_avro(
    range: str = Query(default="all", pattern="^(7d|30d|all)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = _apply_filters(db, user, range, None, None, None, None, None, None, "tx_timestamp", "desc")
    avro_bytes = serialize_transactions_avro(_export_records(items))
    return Response(
        content=avro_bytes,
        media_type="application/avro",
        headers={"Content-Disposition": f'attachment; filename="fraudshield_statement_{range}.avro"'},
    )


@router.get("/export/protobuf")
def export_transactions_protobuf(
    range: str = Query(default="all", pattern="^(7d|30d|all)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = _apply_filters(db, user, range, None, None, None, None, None, None, "tx_timestamp", "desc")
    pb_bytes = serialize_transactions_protobuf(_export_records(items))
    return Response(
        content=pb_bytes,
        media_type="application/x-protobuf",
        headers={"Content-Disposition": f'attachment; filename="fraudshield_statement_{range}.pb"'},
    )


def _md_cell(value: object) -> str:
    """Escape Markdown table pipes and newlines cleanly."""
    return str(value if value is not None else "N/A").replace("|", "\\|").replace("\n", " ").strip()


@router.get("/export/markdown")
def export_transactions_markdown(
    range: str = Query(default="all", pattern="^(7d|30d|all)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = _apply_filters(db, user, range, None, None, None, None, None, None, "tx_timestamp", "desc")
    analytics = _compute_analytics(items)
    lines = [
        "# FinSphere AI — FraudShield Investigation Report",
        "",
        f"- **Account Holder:** {user.full_name} (`{user.user_code}`)",
        f"- **Timeframe:** `{range.upper()}`",
        f"- **Total Transactions:** {analytics['total_transactions']}",
        f"- **Total Volume:** BDT {analytics['total_volume']:,.2f}",
        f"- **Flagged / Critical:** {analytics['suspicious_transactions']}",
        "",
        "| Tx Ref | Date (UTC) | Amount | Type | Source | Recipient | Risk Score | Policy Tier | Status |",
        "|---|---|---:|---|---|---|---:|---|---|",
    ]
    for t in items:
        ts = _normalize_dt(t.tx_timestamp).strftime("%Y-%m-%d %H:%M")
        tier = "Critical Risk" if t.risk_score >= CRITICAL_RISK_THRESHOLD else "Normal / Review Risk"
        lines.append(
            f"| {_md_cell(t.tx_ref)} | {ts} | {t.currency} {t.amount:,.2f} | "
            f"{_md_cell(t.tx_type)} | {_md_cell(t.source_institution)} | "
            f"{_md_cell(t.recipient_name)} | {t.risk_score:.0f}% | {tier} | {_md_cell(t.status)} |"
        )
    return Response(
        content="\n".join(lines) + "\n",
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="fraudshield_statement_{range}.md"'},
    )


@router.get("/{tx_id}")
def get_transaction_detail(
    tx_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    enforce_expired_critical_transactions(db, user_id=user.id)
    tx = db.query(Transaction).filter(Transaction.id == tx_id, Transaction.user_id == user.id).first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    dev = db.query(Device).filter(Device.id == tx.device_id).first() if tx.device_id else None
    return _serialize_tx(tx, include_assessment=True, device_obj=dev)


@router.post("", status_code=201)
def create_and_score_transaction(
    payload: TransactionCreateRequest,
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    t0 = time.perf_counter()
    tx_ref = f"TX-{secrets.token_hex(4).upper()}"
    # Never allow client-supplied risk score overrides in production
    effective_simulated = None if settings.is_production else payload.simulated_risk_score
    tx, dev = _evaluate_and_store_tx(
        db,
        user=user,
        tx_ref=tx_ref,
        tx_timestamp=datetime.now(timezone.utc),
        amount=payload.amount,
        currency=payload.currency,
        tx_type=payload.tx_type,
        sender_name=user.full_name,
        recipient_name=payload.recipient_name,
        recipient_account_raw=payload.recipient_account,
        source_institution=payload.source_institution,
        dest_institution=payload.dest_institution,
        status_val="Completed",
        ip_address=payload.ip_address,
        location_label=payload.location_label,
        latitude=payload.latitude,
        longitude=payload.longitude,
        is_demo_data=effective_simulated is not None,
        simulated_risk_score=effective_simulated,
    )
    elapsed_ms = max(4, round((time.perf_counter() - t0) * 1000, 1))
    write_audit_log(
        db,
        user_id=user.id,
        actor_email=user.email,
        action="TRANSACTION_EVALUATED",
        resource_type="transaction",
        resource_id=tx.tx_ref,
        details={"risk_score": tx.risk_score, "risk_level": tx.risk_level, "status": tx.status},
    )
    out = _serialize_tx(tx, include_assessment=True, device_obj=dev)
    out["evaluation_ms"] = elapsed_ms
    return out


@router.post("/{tx_id}/tier-decision")
def handle_tier_decision(
    tx_id: int,
    payload: TierDecisionRequest,
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    enforce_expired_critical_transactions(db, user_id=user.id)
    tx = db.query(Transaction).filter(Transaction.id == tx_id, Transaction.user_id == user.id).first()
    if not tx or not tx.assessment:
        raise HTTPException(status_code=404, detail="Transaction not found.")

    dev = db.query(Device).filter(Device.id == tx.device_id).first() if tx.device_id else None

    if tx.risk_score >= CRITICAL_RISK_THRESHOLD and payload.action == "APPROVE":
        raise HTTPException(
            status_code=403,
            detail="Critical risk transactions (80–100%) are automatically rejected by security policy and cannot be approved.",
        )

    if tx.status in ("Auto-Rejected", "Rejected by User"):
        if payload.action == "APPROVE":
            raise HTTPException(
                status_code=409,
                detail="Transaction has already been rejected and cannot be approved.",
            )
        return _serialize_tx(tx, include_assessment=True, device_obj=dev)

    if payload.action == "APPROVE":
        updated = (
            db.query(Transaction)
            .filter(
                Transaction.id == tx.id,
                Transaction.user_id == user.id,
                Transaction.status.notin_(("Auto-Rejected", "Rejected by User")),
            )
            .update({"status": "Approved by User"}, synchronize_session="fetch")
        )
        db.commit()
        if updated != 1:
            raise HTTPException(status_code=409, detail="Transaction state changed; approval rejected.")
        db.refresh(tx)
        tx.assessment.human_decision = "Approved by User"
        tx.assessment.reviewed_by = user.email
        audit_action = "TX_USER_APPROVED"
        emit_notification(
            db,
            user_id=user.id,
            category="tx_review",
            severity="info",
            title=f"Transaction Approved ({tx.tx_ref})",
            message=(
                f"Transaction {tx.tx_ref} ({tx.currency} {tx.amount:,.2f} to {tx.recipient_name}) "
                f"was approved. Status: Approved by User."
            ),
            transaction_id=tx.id,
            tx_ref=tx.tx_ref,
            event_type="tx_approved",
            risk_score=tx.risk_score,
            risk_category=classify_risk(tx.risk_score),
            transaction_amount=tx.amount,
            currency=tx.currency,
            transaction_status="Approved by User",
            dedupe_key=f"tx:{tx.id}:tx_approved",
            force_transaction_lifecycle=True,
        )
    elif payload.action == "NOT_APPROVE":
        updated = (
            db.query(Transaction)
            .filter(
                Transaction.id == tx.id,
                Transaction.user_id == user.id,
                Transaction.status.notin_(("Auto-Rejected", "Rejected by User")),
            )
            .update({"status": "Rejected by User", "auto_rejected_at": datetime.now(timezone.utc)}, synchronize_session="fetch")
        )
        db.commit()
        if updated != 1:
            db.refresh(tx)
            return _serialize_tx(tx, include_assessment=True, device_obj=dev)
        db.refresh(tx)
        tx.assessment.human_decision = "Rejected by User"
        tx.assessment.reviewed_by = user.email
        if dev:
            dev.trust_status = "suspicious"
            dev.unusual_tx_count += 1
        audit_action = "TX_USER_REJECTED"
        emit_notification(
            db,
            user_id=user.id,
            category="critical_risk" if tx.risk_score >= CRITICAL_RISK_THRESHOLD else "fraud_alert",
            severity="critical" if tx.risk_score >= CRITICAL_RISK_THRESHOLD else "warning",
            title=f"Transaction Rejected ({tx.tx_ref})",
            message=(
                f"Transaction {tx.tx_ref} ({tx.currency} {tx.amount:,.2f} to {tx.recipient_name}) "
                f"was cancelled/rejected by account owner."
            ),
            transaction_id=tx.id,
            tx_ref=tx.tx_ref,
            event_type="tx_rejected",
            risk_score=tx.risk_score,
            risk_category=classify_risk(tx.risk_score),
            transaction_amount=tx.amount,
            currency=tx.currency,
            transaction_status="Rejected by User",
            dedupe_key=f"tx:{tx.id}:tx_rejected",
            force_transaction_lifecycle=True,
        )
    else:
        # CONFIRM_ALERT checks deadline enforcement and marks alert acknowledged/rejected atomically
        if tx.status == "Pending Auto-Rejection":
            updated = (
                db.query(Transaction)
                .filter(Transaction.id == tx.id, Transaction.user_id == user.id, Transaction.status == "Pending Auto-Rejection")
                .update({"status": "Auto-Rejected", "auto_rejected_at": datetime.now(timezone.utc)}, synchronize_session="fetch")
            )
            db.commit()
            db.refresh(tx)
        tx.assessment.human_decision = "Auto-Rejected (Critical Alert)"
        tx.assessment.reviewed_by = user.email
        audit_action = "CRITICAL_ALERT_CONFIRMED"
        emit_notification(
            db,
            user_id=user.id,
            category="critical_risk",
            severity="critical",
            title=f"Transaction Rejected ({tx.tx_ref})",
            message=(
                f"Critical-risk transaction {tx.tx_ref} ({tx.currency} {tx.amount:,.2f}, "
                f"Risk {tx.risk_score:.0f}%) was rejected."
            ),
            transaction_id=tx.id,
            tx_ref=tx.tx_ref,
            event_type="tx_rejected",
            risk_score=tx.risk_score,
            risk_category=classify_risk(tx.risk_score),
            transaction_amount=tx.amount,
            currency=tx.currency,
            transaction_status=tx.status,
            dedupe_key=f"tx:{tx.id}:tx_rejected",
            force_transaction_lifecycle=True,
        )

    db.commit()
    write_audit_log(
        db,
        user_id=user.id,
        actor_email=user.email,
        action=audit_action,
        resource_type="transaction",
        resource_id=tx.tx_ref,
        details={"status": tx.status},
    )
    return _serialize_tx(tx, include_assessment=True, device_obj=dev)


@router.post("/{tx_id}/decision")
def submit_human_decision(
    tx_id: int,
    payload: HumanDecisionRequest,
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    enforce_expired_critical_transactions(db, user_id=user.id)
    tx = db.query(Transaction).filter(Transaction.id == tx_id, Transaction.user_id == user.id).first()
    if not tx or not tx.assessment:
        raise HTTPException(status_code=404, detail="Transaction assessment not found.")
    if tx.risk_score >= CRITICAL_RISK_THRESHOLD and payload.decision == "Approved":
        raise HTTPException(
            status_code=403,
            detail="Critical risk transactions (80–100%) cannot be approved.",
        )
    if tx.status in ("Auto-Rejected", "Rejected by User") and payload.decision == "Approved":
        raise HTTPException(
            status_code=409,
            detail="Rejected transactions cannot be re-approved.",
        )
    tx.assessment.human_decision = payload.decision
    tx.assessment.reviewed_by = user.email
    if payload.decision == "Approved":
        tx.status = "Completed"
        ev_type = "tx_approved"
        sev = "info"
    elif payload.decision == "Confirmed Fraud":
        tx.status = "Flagged"
        ev_type = "tx_rejected"
        sev = "critical"
    else:
        tx.status = "Pending Review"
        ev_type = "tx_status_changed"
        sev = "warning"
    db.commit()
    emit_notification(
        db,
        user_id=user.id,
        category="critical_risk" if tx.risk_score >= CRITICAL_RISK_THRESHOLD else "tx_review",
        severity=sev,
        title=f"Transaction Status Updated ({tx.tx_ref})",
        message=f"Transaction {tx.tx_ref} ({tx.currency} {tx.amount:,.2f}) status changed to {tx.status}.",
        transaction_id=tx.id,
        tx_ref=tx.tx_ref,
        event_type=ev_type,
        risk_score=tx.risk_score,
        risk_category=classify_risk(tx.risk_score),
        transaction_amount=tx.amount,
        currency=tx.currency,
        transaction_status=tx.status,
        dedupe_key=f"tx:{tx.id}:status:{tx.status}",
        force_transaction_lifecycle=True,
    )
    write_audit_log(
        db,
        user_id=user.id,
        actor_email=user.email,
        action="HUMAN_REVIEW_DECISION",
        resource_type="transaction",
        resource_id=tx.tx_ref,
        details={"decision": payload.decision, "notes": payload.notes},
    )
    return _serialize_tx(tx, include_assessment=True)


@router.post("/upload-statement")
async def upload_statement(
    institution: str = Form(default="Uploaded Statement"),
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    content = await file.read()
    parser_map = {
        ".csv": parse_csv_statement,
        ".pdf": parse_pdf_statement,
        ".xlsx": parse_xlsx_statement,
        ".jsonl": parse_jsonl_statement,
        ".xml": parse_xml_statement,
        ".yaml": parse_yaml_statement,
        ".yml": parse_yaml_statement,
        ".html": parse_html_statement,
        ".htm": parse_html_statement,
        ".md": parse_markdown_statement,
        ".avro": parse_avro_statement,
        ".pb": parse_protobuf_statement,
    }
    try:
        ext, file_hash = validate_upload_file(file.filename or "", content, settings.MAX_UPLOAD_SIZE_BYTES)
        if ext in (".png", ".jpg", ".jpeg", ".webp"):
            parsed = await parse_image_statement(content, ext, institution, user.full_name, settings)
        else:
            parsed = parser_map[ext](content, institution, user.full_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    artifact = store_object_artifact(
        db,
        user_id=user.id,
        filename=file.filename or f"statement{ext}",
        content=content,
        content_type=file.content_type or "application/octet-stream",
    )

    imported_count = 0
    skipped_duplicates = 0
    for row in parsed:
        dup = (
            db.query(Transaction)
            .filter(Transaction.user_id == user.id, Transaction.tx_ref == row["tx_ref"])
            .first()
        )
        if dup:
            skipped_duplicates += 1
            continue
        _evaluate_and_store_tx(
            db,
            user=user,
            tx_ref=row["tx_ref"],
            tx_timestamp=row["tx_timestamp"],
            amount=row["amount"],
            currency=row["currency"],
            tx_type=row["tx_type"],
            sender_name=row["sender_name"],
            recipient_name=row["recipient_name"],
            recipient_account_raw=row["recipient_account"],
            source_institution=row["source_institution"],
            dest_institution=row["dest_institution"],
            status_val=row["status"],
            ip_address=row["ip_address"],
            location_label=row["location_label"],
            latitude=None,
            longitude=None,
            is_demo_data=False,
            source_file_hash=file_hash,
        )
        imported_count += 1

    insert_nosql_document(
        "statement_imports",
        {
            "user_id": user.id,
            "filename": file.filename,
            "format_ext": ext,
            "file_hash": file_hash,
            "object_key": artifact.object_key,
            "storage_backend": artifact.storage_backend,
            "imported_count": imported_count,
            "skipped_duplicates": skipped_duplicates,
        },
    )

    write_audit_log(
        db,
        user_id=user.id,
        actor_email=user.email,
        action="STATEMENT_IMPORTED",
        resource_type="statement",
        resource_id=file_hash[:16],
        details={
            "filename": file.filename,
            "object_key": artifact.object_key,
            "storage_backend": artifact.storage_backend,
            "imported": imported_count,
            "duplicates_skipped": skipped_duplicates,
        },
    )
    return {
        "filename": file.filename,
        "file_hash": file_hash[:16],
        "object_key": artifact.object_key,
        "storage_backend": artifact.storage_backend,
        "imported_count": imported_count,
        "skipped_duplicates": skipped_duplicates,
    }
