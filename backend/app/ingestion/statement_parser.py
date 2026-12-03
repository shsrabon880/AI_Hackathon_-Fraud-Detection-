import csv
import hashlib
from html.parser import HTMLParser
import io
import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Tuple
import xml.etree.ElementTree as ET

from openpyxl import load_workbook
from pypdf import PdfReader
import yaml

from app.ingestion.binary_formats import (
    extract_receipt_rows_with_vision,
    inspect_image_metadata,
    parse_avro_rows,
    parse_protobuf_rows,
)


ALLOWED_EXTENSIONS = {
    ".csv",
    ".pdf",
    ".xlsx",
    ".jsonl",
    ".xml",
    ".yaml",
    ".yml",
    ".html",
    ".htm",
    ".md",
    ".avro",
    ".pb",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
}


def validate_upload_file(filename: str, content: bytes, max_bytes: int) -> Tuple[str, str]:
    """Validate file extension, size, basic magic bytes, and compute SHA-256 lineage hash."""
    lower = (filename or "").lower().strip()
    ext = ""
    for candidate in sorted(ALLOWED_EXTENSIONS, key=len, reverse=True):
        if lower.endswith(candidate):
            ext = candidate
            break
    if not ext:
        raise ValueError(
            "Unsupported file type. Allowed formats: .csv, .pdf, .xlsx, .jsonl, .xml, .yaml, .html, .md, .avro, .pb, and receipt images (.png, .jpg, .webp)."
        )

    if len(content) == 0:
        raise ValueError("Uploaded file is empty.")
    if len(content) > max_bytes:
        raise ValueError(f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.")

    if ext == ".pdf" and not content.startswith(b"%PDF-"):
        raise ValueError("Invalid PDF file signature.")
    if ext == ".xlsx" and not content.startswith(b"PK"):
        raise ValueError("Invalid XLSX archive signature.")
    if ext == ".avro" and not content.startswith(b"Obj\x01"):
        raise ValueError("Invalid Apache Avro container signature.")
    if ext in (".png", ".jpg", ".jpeg", ".webp"):
        inspect_image_metadata(ext, content)

    file_hash = hashlib.sha256(content).hexdigest()
    return ext, file_hash


def _parse_timestamp(raw: str) -> datetime:
    cleaned = (raw or "").strip()
    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d",
        "%d/%m/%Y %H:%M",
        "%d/%m/%Y",
        "%d-%m-%Y",
    ]
    for fmt in formats:
        try:
            dt = datetime.strptime(cleaned[:19], fmt)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return datetime.now(timezone.utc)


def _clean_amount(raw: str) -> float:
    cleaned = re.sub(r"[^\d.\-]", "", str(raw or "0"))
    try:
        val = abs(float(cleaned))
        return round(val, 2)
    except ValueError:
        return 0.0


def _decode_text(content: bytes) -> str:
    """Decode uploaded text bytes safely with UTF-8 BOM fallback to Latin-1."""
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("latin-1")


def _stringify_cell(value: Any) -> str:
    """Convert raw CSV, Excel, or JSON cell values into stripped text."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    return str(value).strip()


def _normalize_statement_row(
    row_dict: Dict[str, Any],
    idx: int,
    default_institution: str,
    sender_name: str,
    ref_prefix: str,
) -> Dict[str, Any] | None:
    """Normalize a single heterogeneous statement row into FinSphere's transaction schema."""
    norm = {
        str(k).strip().lower(): _stringify_cell(v)
        for k, v in row_dict.items()
        if k is not None and str(k).strip()
    }
    amount = _clean_amount(
        norm.get("amount") or norm.get("debit") or norm.get("credit") or norm.get("tx_amount") or "0"
    )
    if amount <= 0:
        return None

    tx_ref = (
        norm.get("tx_ref")
        or norm.get("tx ref")
        or norm.get("transaction_id")
        or norm.get("transaction id")
        or norm.get("reference")
        or norm.get("trx_id")
        or f"{ref_prefix}-{hashlib.md5(f'{idx}-{norm}'.encode()).hexdigest()[:10].upper()}"
    )
    raw_date = (
        norm.get("date")
        or norm.get("date (utc)")
        or norm.get("tx_timestamp")
        or norm.get("timestamp")
        or norm.get("time")
        or ""
    )
    tx_type = norm.get("type") or norm.get("tx_type") or norm.get("description") or "Transfer"
    recipient = norm.get("recipient") or norm.get("recipient_name") or norm.get("to") or "Imported Beneficiary"
    rec_acct = norm.get("recipient_account") or norm.get("account") or norm.get("to_account") or "****0000"
    source_inst = (
        norm.get("source_institution")
        or norm.get("source")
        or norm.get("bank")
        or default_institution
    )
    dest_inst = norm.get("dest_institution") or norm.get("destination_bank") or norm.get("destination") or None
    status = norm.get("status") or "Completed"

    return {
        "tx_ref": tx_ref[:80],
        "tx_timestamp": _parse_timestamp(raw_date),
        "amount": amount,
        "currency": (norm.get("currency") or "BDT")[:8],
        "tx_type": tx_type[:48],
        "sender_name": (norm.get("sender") or norm.get("sender_name") or sender_name)[:120],
        "recipient_name": recipient[:120],
        "recipient_account": rec_acct[:64],
        "source_institution": source_inst[:120],
        "dest_institution": dest_inst[:120] if dest_inst else None,
        "status": status[:32],
        "ip_address": norm.get("ip_address") or None,
        "location_label": (norm.get("location") or norm.get("location_label") or "Dhaka, Bangladesh")[:160],
    }


def parse_csv_statement(content: bytes, default_institution: str, sender_name: str) -> List[Dict[str, Any]]:
    """Parse, clean, and schema-normalize a CSV bank/MFS statement."""
    text = _decode_text(content)
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV file has no header row.")

    records: List[Dict[str, Any]] = []
    for idx, row in enumerate(reader, start=1):
        normalized = _normalize_statement_row(row, idx, default_institution, sender_name, "CSV")
        if normalized:
            records.append(normalized)

    if not records:
        raise ValueError("No valid transaction rows found in the CSV statement.")
    return records


def parse_xlsx_statement(content: bytes, default_institution: str, sender_name: str) -> List[Dict[str, Any]]:
    """Parse, clean, and schema-normalize an Excel (.xlsx) bank/MFS statement."""
    try:
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:
        raise ValueError(f"Unable to read Excel workbook: {exc}")

    records: List[Dict[str, Any]] = []
    try:
        ws = wb.active
        if ws is None:
            raise ValueError("Excel workbook has no active worksheet.")

        headers: List[str] = []
        row_idx = 0
        for raw_row in ws.iter_rows(values_only=True):
            if not any(cell is not None and str(cell).strip() for cell in raw_row):
                continue
            if not headers:
                headers = [_stringify_cell(cell) for cell in raw_row]
                continue
            row_idx += 1
            row_map = {
                headers[col_i]: raw_row[col_i]
                for col_i in range(min(len(headers), len(raw_row)))
                if headers[col_i]
            }
            normalized = _normalize_statement_row(row_map, row_idx, default_institution, sender_name, "XLSX")
            if normalized:
                records.append(normalized)
    finally:
        wb.close()

    if not records:
        raise ValueError("No valid transaction rows found in the XLSX statement.")
    return records


def parse_jsonl_statement(content: bytes, default_institution: str, sender_name: str) -> List[Dict[str, Any]]:
    """Parse, clean, and schema-normalize a JSON Lines (.jsonl) bank/MFS statement."""
    text = _decode_text(content)
    records: List[Dict[str, Any]] = []
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON on line {line_no}: {exc.msg}")
        if not isinstance(obj, dict):
            raise ValueError(f"JSONL line {line_no} must be a JSON object.")
        normalized = _normalize_statement_row(obj, line_no, default_institution, sender_name, "JSONL")
        if normalized:
            records.append(normalized)

    if not records:
        raise ValueError("No valid transaction rows found in the JSONL statement.")
    return records


def parse_pdf_statement(content: bytes, default_institution: str, sender_name: str) -> List[Dict[str, Any]]:
    """Extract structured transactions from text-based PDF bank/MFS statements."""
    reader = PdfReader(io.BytesIO(content))
    full_text = "\n".join(page.extract_text() or "" for page in reader.pages)
    if not full_text.strip():
        raise ValueError("PDF contains no extractable text (scanned image PDFs require OCR).")

    records: List[Dict[str, Any]] = []
    # Match lines containing a date (YYYY-MM-DD or DD/MM/YYYY) and a monetary amount
    pattern = re.compile(
        r"(?P<date>\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})\s+(?P<desc>[A-Za-z0-9\s\-_./*]+?)\s+(?P<amt>[\d,]+\.\d{2})"
    )
    for idx, match in enumerate(pattern.finditer(full_text), start=1):
        amount = _clean_amount(match.group("amt"))
        if amount <= 0:
            continue
        desc = match.group("desc").strip()
        tx_ref = f"PDF-{hashlib.md5(f'{idx}-{match.group(0)}'.encode()).hexdigest()[:10].upper()}"
        records.append({
            "tx_ref": tx_ref,
            "tx_timestamp": _parse_timestamp(match.group("date")),
            "amount": amount,
            "currency": "BDT",
            "tx_type": "Statement Transfer",
            "sender_name": sender_name,
            "recipient_name": desc[:80],
            "recipient_account": "****PDF",
            "source_institution": default_institution,
            "dest_institution": None,
            "status": "Completed",
            "ip_address": None,
            "location_label": "Statement Import",
        })

    if not records:
        raise ValueError("Could not detect standard date + amount transaction lines in this PDF statement.")
    return records


def _normalize_row_collection(
    raw_rows: Iterable[Dict[str, Any]],
    default_institution: str,
    sender_name: str,
    ref_prefix: str,
    empty_error: str,
) -> List[Dict[str, Any]]:
    """Normalize an iterable of heterogeneous dicts cleanly and enforce non-empty output."""
    records: List[Dict[str, Any]] = []
    for idx, row in enumerate(raw_rows, start=1):
        normalized = _normalize_statement_row(row, idx, default_institution, sender_name, ref_prefix)
        if normalized:
            records.append(normalized)
    if not records:
        raise ValueError(empty_error)
    return records


def parse_xml_statement(content: bytes, default_institution: str, sender_name: str) -> List[Dict[str, Any]]:
    """Parse ISO-style XML bank/MFS statements safely with DTD/XXE guards."""
    text = _decode_text(content)
    upper = text.upper()
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
        raise ValueError("XML DOCTYPE/ENTITY declarations are rejected for security.")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid XML statement: {exc}")

    tx_nodes: List[ET.Element] = []
    for tag in ("transaction", "Transaction", "record", "Record", "row", "Row", "entry", "item", "tx"):
        found = root.findall(f".//{tag}")
        if found:
            tx_nodes = found
            break
    if not tx_nodes and len(root):
        tx_nodes = list(root)

    raw_rows: List[Dict[str, Any]] = []
    for node in tx_nodes:
        row: Dict[str, Any] = dict(node.attrib)
        for child in node:
            key = child.tag.split("}")[-1]
            if child.text and child.text.strip():
                row[key] = child.text.strip()
        if row:
            raw_rows.append(row)

    return _normalize_row_collection(
        raw_rows, default_institution, sender_name, "XML", "No valid transaction elements found in XML statement."
    )


def parse_yaml_statement(content: bytes, default_institution: str, sender_name: str) -> List[Dict[str, Any]]:
    """Parse structured YAML bank/MFS transaction lists cleanly via yaml.safe_load."""
    text = _decode_text(content)
    try:
        loaded = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML statement: {exc}")

    rows: Any = loaded
    if isinstance(loaded, dict):
        for container_key in ("transactions", "records", "items", "rows"):
            if isinstance(loaded.get(container_key), list):
                rows = loaded[container_key]
                break
        else:
            rows = [loaded]
    if not isinstance(rows, list):
        raise ValueError("YAML statement must contain a list of transaction objects.")

    dict_rows = [r for r in rows if isinstance(r, dict)]
    return _normalize_row_collection(
        dict_rows, default_institution, sender_name, "YAML", "No valid transaction objects found in YAML statement."
    )


class _HTMLTableExtractor(HTMLParser):
    """Lightweight stdlib HTML table parser extracting <tr>/<th>/<td> grids cleanly."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: List[List[str]] = []
        self._in_row = False
        self._in_cell = False
        self._current_row: List[str] = []
        self._current_cell: List[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower == "tr":
            self._in_row = True
            self._current_row = []
        elif self._in_row and lower in ("td", "th"):
            self._in_cell = True
            self._current_cell = []

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._current_cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in ("td", "th") and self._in_cell:
            self._current_row.append("".join(self._current_cell).strip())
            self._in_cell = False
        elif lower == "tr" and self._in_row:
            if any(cell for cell in self._current_row):
                self.rows.append(self._current_row)
            self._in_row = False


def parse_html_statement(content: bytes, default_institution: str, sender_name: str) -> List[Dict[str, Any]]:
    """Extract tabular transactions from HTML bank/MFS statements or exported reports."""
    text = _decode_text(content)
    parser = _HTMLTableExtractor()
    parser.feed(text)
    if len(parser.rows) < 2:
        raise ValueError("HTML statement must contain a table header row and at least one transaction row.")

    headers = parser.rows[0]
    raw_rows = [
        {headers[i]: row[i] for i in range(min(len(headers), len(row))) if headers[i]}
        for row in parser.rows[1:]
    ]
    return _normalize_row_collection(
        raw_rows, default_institution, sender_name, "HTML", "No valid transaction rows found in HTML table."
    )


def parse_markdown_statement(content: bytes, default_institution: str, sender_name: str) -> List[Dict[str, Any]]:
    """Parse GitHub-Flavored Markdown pipe tables (including FinSphere .md reports)."""
    text = _decode_text(content)
    table_lines = [line.strip() for line in text.splitlines() if "|" in line and line.strip().startswith("|")]
    if len(table_lines) < 3:
        raise ValueError("Markdown statement must include a GFM pipe table header, separator, and data rows.")

    def _split_md_row(line: str) -> List[str]:
        inner = line.strip().strip("|")
        return [cell.replace("\\|", "|").strip() for cell in re.split(r"(?<!\\)\|", inner)]

    headers = _split_md_row(table_lines[0])
    raw_rows: List[Dict[str, Any]] = []
    for line in table_lines[1:]:
        cells = _split_md_row(line)
        if all(re.fullmatch(r":?-{2,}:?", c or "---") for c in cells):
            continue
        raw_rows.append({headers[i]: cells[i] for i in range(min(len(headers), len(cells))) if headers[i]})

    return _normalize_row_collection(
        raw_rows, default_institution, sender_name, "MD", "No valid transaction rows found in Markdown table."
    )


def parse_avro_statement(content: bytes, default_institution: str, sender_name: str) -> List[Dict[str, Any]]:
    """Decode Apache Avro binary statement containers and normalize each transaction record."""
    raw_rows = parse_avro_rows(content)
    return _normalize_row_collection(
        raw_rows, default_institution, sender_name, "AVRO", "No valid transaction records found in Avro file."
    )


def parse_protobuf_statement(content: bytes, default_institution: str, sender_name: str) -> List[Dict[str, Any]]:
    """Decode Protobuf FinSphereStatementBatch wire bytes and normalize each transaction record."""
    raw_rows = parse_protobuf_rows(content)
    return _normalize_row_collection(
        raw_rows, default_institution, sender_name, "PB", "No valid transactions decoded from Protobuf file."
    )


async def parse_image_statement(
    content: bytes,
    ext: str,
    default_institution: str,
    sender_name: str,
    settings: Any,
) -> List[Dict[str, Any]]:
    """Extract structured transactions from PNG/JPEG/WEBP payment receipt screenshots."""
    raw_rows = await extract_receipt_rows_with_vision(content, ext, settings)
    return _normalize_row_collection(
        raw_rows, default_institution, sender_name, "IMG", "No valid transaction fields detected in receipt image."
    )
