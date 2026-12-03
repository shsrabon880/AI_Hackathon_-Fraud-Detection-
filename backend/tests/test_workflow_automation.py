import io
import json
import struct
import zlib
from datetime import datetime

import pytest
from openpyxl import Workbook

from app.agents.orchestrator import get_orchestrator_engine_status, run_agentic_decision_workflow
from app.agents.pydantic_fraud_agent import build_typed_fraud_report, get_pydantic_ai_status
from app.api.v1.transactions import _md_cell
from app.core.config import get_settings
from app.ingestion.binary_formats import (
    inspect_image_metadata,
    serialize_transactions_avro,
    serialize_transactions_protobuf,
)
from app.ingestion.statement_parser import (
    parse_avro_statement,
    parse_html_statement,
    parse_jsonl_statement,
    parse_markdown_statement,
    parse_protobuf_statement,
    parse_xlsx_statement,
    parse_xml_statement,
    parse_yaml_statement,
    validate_upload_file,
)
from app.services.automation_dispatcher import get_workflow_automation_status


def test_ollama_local_llm_config_defaults():
    settings = get_settings()
    assert settings.OLLAMA_ENABLED is True
    assert settings.OLLAMA_BASE_URL.startswith("http")
    assert len(settings.OLLAMA_MODEL) > 0


def test_agentic_workflow_nodes_and_thresholds():
    res_norm = run_agentic_decision_workflow(
        ml_score=40.0,
        graph_score=20.0,
        ip_risk_score=15.0,
        device_trust_status="trusted",
        amount=12000.0,
        feature_explanations=[{"label": "Normal Amount"}],
    )
    assert res_norm["risk_level"] == "Normal / Review Risk"
    assert res_norm["workflow_trace"] == [
        "rule_evaluation_node",
        "risk_fusion_node",
        "decision_node",
        "communication_node",
    ]

    res_crit = run_agentic_decision_workflow(
        ml_score=95.0,
        graph_score=85.0,
        ip_risk_score=90.0,
        device_trust_status="blocked",
        amount=150000.0,
        feature_explanations=[{"label": "TOR Exit Node"}],
    )
    assert res_crit["risk_level"] == "Critical Risk"
    assert res_crit["overall_score"] >= 80.0
    assert res_crit["communication_preview"]["requires_human_approval"] is True


def test_workflow_automation_status_structure():
    status = get_workflow_automation_status()
    assert status["enabled"] is True
    assert status["langgraph"]["framework"] == "LangGraph"
    providers = {w["provider"] for w in status["webhooks"]}
    assert providers == {"n8n", "zapier", "make"}
    engine = get_orchestrator_engine_status()
    assert len(engine["nodes"]) == 4


def test_pydantic_ai_typed_fraud_report():
    report = build_typed_fraud_report(
        risk_score=92.0,
        risk_category="Critical Risk",
        recommended_action="Critical Alert & 5s Auto-Rejection",
        key_signals=["TOR Exit Node", "High Amount"],
    )
    assert report.requires_auto_reject is True
    assert report.risk_category == "Critical Risk"
    status = get_pydantic_ai_status()
    assert status["framework"] == "Pydantic-AI"


def test_xlsx_statement_validation_and_parsing():
    wb = Workbook()
    ws = wb.active
    ws.append(["Date", "Transaction_ID", "Amount", "Type", "Recipient", "Account", "Status"])
    ws.append([datetime(2026, 5, 1, 10, 30), "XLSX-001", 4500.50, "Send Money", "Karim Store", "01711112222", "Completed"])
    buf = io.BytesIO()
    wb.save(buf)
    xlsx_bytes = buf.getvalue()

    ext, file_hash = validate_upload_file("bkash_statement.xlsx", xlsx_bytes, 5 * 1024 * 1024)
    assert ext == ".xlsx"
    assert len(file_hash) == 64

    with pytest.raises(ValueError, match="Invalid XLSX archive signature"):
        validate_upload_file("fake.xlsx", b"not-a-zip", 5 * 1024 * 1024)

    rows = parse_xlsx_statement(xlsx_bytes, "bKash", "Ayesha Rahman")
    assert len(rows) == 1
    assert rows[0]["tx_ref"] == "XLSX-001"
    assert rows[0]["amount"] == 4500.50
    assert rows[0]["recipient_name"] == "Karim Store"
    assert rows[0]["source_institution"] == "bKash"


def test_jsonl_statement_parsing_and_markdown_cell_escaping():
    lines = [
        json.dumps({"tx_ref": "JSONL-001", "date": "2026-05-02", "amount": 12500, "recipient": "Dhaka Mart", "currency": "BDT"}),
        "",
        json.dumps({"trx_id": "JSONL-002", "timestamp": "2026-05-03T12:00:00", "amount": "9,999.75", "type": "Merchant Pay"}),
    ]
    raw = "\n".join(lines).encode("utf-8")
    ext, _ = validate_upload_file("nagad_export.jsonl", raw, 5 * 1024 * 1024)
    assert ext == ".jsonl"

    rows = parse_jsonl_statement(raw, "Nagad", "Ayesha Rahman")
    assert len(rows) == 2
    assert rows[0]["tx_ref"] == "JSONL-001"
    assert rows[1]["amount"] == 9999.75
    assert rows[1]["tx_type"] == "Merchant Pay"

    with pytest.raises(ValueError, match="Invalid JSON on line 1"):
        parse_jsonl_statement(b"{bad json", "Nagad", "Ayesha Rahman")

    assert _md_cell("A|B\nC") == "A\\|B C"


def test_xml_yaml_html_and_markdown_table_parsers():
    xml_bytes = (
        b'<?xml version="1.0"?><statement>'
        b'<transaction><tx_ref>XML-1</tx_ref><date>2026-06-01</date><amount>3200.50</amount><recipient>TechShop</recipient></transaction>'
        b'</statement>'
    )
    xml_rows = parse_xml_statement(xml_bytes, "City Bank", "Ayesha Rahman")
    assert len(xml_rows) == 1
    assert xml_rows[0]["tx_ref"] == "XML-1"
    assert xml_rows[0]["amount"] == 3200.50

    with pytest.raises(ValueError, match="DOCTYPE/ENTITY"):
        parse_xml_statement(b'<!DOCTYPE foo><statement><transaction><amount>10</amount></transaction></statement>', "City Bank", "Ayesha")

    yaml_bytes = b"transactions:\n  - tx_ref: YAML-1\n    amount: 8500\n    type: Cash Out\n    recipient: Agent Dhaka\n"
    yaml_rows = parse_yaml_statement(yaml_bytes, "bKash", "Ayesha Rahman")
    assert len(yaml_rows) == 1
    assert yaml_rows[0]["tx_ref"] == "YAML-1"
    assert yaml_rows[0]["amount"] == 8500.0

    html_bytes = b"<table><tr><th>Tx Ref</th><th>Date</th><th>Amount</th><th>Recipient</th></tr><tr><td>HTML-1</td><td>2026-06-02</td><td>BDT 1,450.00</td><td>BookStore</td></tr></table>"
    html_rows = parse_html_statement(html_bytes, "Nagad", "Ayesha Rahman")
    assert len(html_rows) == 1
    assert html_rows[0]["tx_ref"] == "HTML-1"
    assert html_rows[0]["amount"] == 1450.0

    md_bytes = b"| Tx Ref | Date (UTC) | Amount | Recipient |\n|---|---|---:|---|\n| MD-1 | 2026-06-03 | BDT 7,250.25 | ElectroHub |\n"
    md_rows = parse_markdown_statement(md_bytes, "Rocket", "Ayesha Rahman")
    assert len(md_rows) == 1
    assert md_rows[0]["tx_ref"] == "MD-1"
    assert md_rows[0]["amount"] == 7250.25


def test_avro_protobuf_and_png_metadata_parsers():
    sample = [
        {
            "tx_ref": "BIN-101",
            "tx_timestamp": "2026-06-05T08:00:00+00:00",
            "amount": 19500.0,
            "currency": "BDT",
            "tx_type": "Transfer",
            "sender_name": "Ayesha Rahman",
            "recipient_name": "Jamuna Traders",
            "recipient_account": "****4321",
            "source_institution": "BRAC Bank",
            "dest_institution": "bKash",
            "status": "Completed",
            "ip_address": "103.10.20.30",
            "location_label": "Dhaka",
            "risk_score": 25.0,
            "risk_level": "Normal / Review Risk",
        }
    ]
    avro_bytes = serialize_transactions_avro(sample)
    ext_a, _ = validate_upload_file("batch.avro", avro_bytes, 5 * 1024 * 1024)
    assert ext_a == ".avro"
    avro_rows = parse_avro_statement(avro_bytes, "BRAC Bank", "Ayesha Rahman")
    assert len(avro_rows) == 1
    assert avro_rows[0]["tx_ref"] == "BIN-101"
    assert avro_rows[0]["amount"] == 19500.0

    pb_bytes = serialize_transactions_protobuf(sample)
    ext_p, _ = validate_upload_file("batch.pb", pb_bytes, 5 * 1024 * 1024)
    assert ext_p == ".pb"
    pb_rows = parse_protobuf_statement(pb_bytes, "BRAC Bank", "Ayesha Rahman")
    assert len(pb_rows) == 1
    assert pb_rows[0]["tx_ref"] == "BIN-101"
    assert pb_rows[0]["amount"] == 19500.0

    def _png_chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", 640, 480, 8, 2, 0, 0, 0)
    receipt_payload = json.dumps({"tx_ref": "IMG-99", "amount": 2500, "recipient": "City Cafe"}).encode("utf-8")
    png_bytes = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"tEXt", b"finsphere_tx\x00" + receipt_payload) + _png_chunk(b"IEND", b"")
    ext_i, _ = validate_upload_file("receipt.png", png_bytes, 5 * 1024 * 1024)
    assert ext_i == ".png"
    img_meta = inspect_image_metadata(".png", png_bytes)
    assert img_meta["width"] == 640 and img_meta["height"] == 480
    assert img_meta["embedded_json"]["tx_ref"] == "IMG-99"
