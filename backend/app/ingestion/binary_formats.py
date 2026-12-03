"""Binary (Avro, Protobuf) and Receipt Image serialization/parsing helpers for FinSphere AI."""

import base64
import io
import json
import struct
import zlib
from typing import Any, Dict, Iterable, List, Optional, Tuple

from avro.datafile import DataFileReader, DataFileWriter
from avro.io import DatumReader, DatumWriter
from avro.schema import parse as avro_parse_schema
from google.protobuf import descriptor_pb2, descriptor_pool, message_factory
import httpx

FINSPHERE_AVRO_SCHEMA_JSON = json.dumps(
    {
        "namespace": "ai.finsphere.fraudshield",
        "type": "record",
        "name": "FinSphereTransactionRecord",
        "fields": [
            {"name": "tx_ref", "type": "string"},
            {"name": "tx_timestamp", "type": "string"},
            {"name": "amount", "type": "double"},
            {"name": "currency", "type": "string"},
            {"name": "tx_type", "type": "string"},
            {"name": "sender_name", "type": "string"},
            {"name": "recipient_name", "type": "string"},
            {"name": "recipient_account", "type": "string"},
            {"name": "source_institution", "type": "string"},
            {"name": "dest_institution", "type": ["null", "string"], "default": None},
            {"name": "status", "type": "string"},
            {"name": "ip_address", "type": ["null", "string"], "default": None},
            {"name": "location_label", "type": ["null", "string"], "default": None},
            {"name": "risk_score", "type": ["null", "double"], "default": None},
            {"name": "risk_level", "type": ["null", "string"], "default": None},
        ],
    }
)
FINSPHERE_AVRO_SCHEMA = avro_parse_schema(FINSPHERE_AVRO_SCHEMA_JSON)

_PB_CLASSES: Optional[Tuple[Any, Any]] = None


def _get_protobuf_classes() -> Tuple[Any, Any]:
    """Build and cache dynamic FinSphereTransaction & FinSphereStatementBatch Protobuf classes."""
    global _PB_CLASSES
    if _PB_CLASSES is not None:
        return _PB_CLASSES

    fdp = descriptor_pb2.FileDescriptorProto()
    fdp.name = "finsphere_statement.proto"
    fdp.package = "finsphere.fraudshield"
    fdp.syntax = "proto3"

    tx_msg = fdp.message_type.add()
    tx_msg.name = "FinSphereTransaction"
    tx_fields = [
        ("tx_ref", 1, descriptor_pb2.FieldDescriptorProto.TYPE_STRING),
        ("tx_timestamp", 2, descriptor_pb2.FieldDescriptorProto.TYPE_STRING),
        ("amount", 3, descriptor_pb2.FieldDescriptorProto.TYPE_DOUBLE),
        ("currency", 4, descriptor_pb2.FieldDescriptorProto.TYPE_STRING),
        ("tx_type", 5, descriptor_pb2.FieldDescriptorProto.TYPE_STRING),
        ("sender_name", 6, descriptor_pb2.FieldDescriptorProto.TYPE_STRING),
        ("recipient_name", 7, descriptor_pb2.FieldDescriptorProto.TYPE_STRING),
        ("recipient_account", 8, descriptor_pb2.FieldDescriptorProto.TYPE_STRING),
        ("source_institution", 9, descriptor_pb2.FieldDescriptorProto.TYPE_STRING),
        ("dest_institution", 10, descriptor_pb2.FieldDescriptorProto.TYPE_STRING),
        ("status", 11, descriptor_pb2.FieldDescriptorProto.TYPE_STRING),
        ("ip_address", 12, descriptor_pb2.FieldDescriptorProto.TYPE_STRING),
        ("location_label", 13, descriptor_pb2.FieldDescriptorProto.TYPE_STRING),
        ("risk_score", 14, descriptor_pb2.FieldDescriptorProto.TYPE_DOUBLE),
        ("risk_level", 15, descriptor_pb2.FieldDescriptorProto.TYPE_STRING),
    ]
    for name, number, ftype in tx_fields:
        field = tx_msg.field.add()
        field.name = name
        field.number = number
        field.label = descriptor_pb2.FieldDescriptorProto.LABEL_OPTIONAL
        field.type = ftype

    batch_msg = fdp.message_type.add()
    batch_msg.name = "FinSphereStatementBatch"
    rec_field = batch_msg.field.add()
    rec_field.name = "transactions"
    rec_field.number = 1
    rec_field.label = descriptor_pb2.FieldDescriptorProto.LABEL_REPEATED
    rec_field.type = descriptor_pb2.FieldDescriptorProto.TYPE_MESSAGE
    rec_field.type_name = ".finsphere.fraudshield.FinSphereTransaction"

    pool = descriptor_pool.Default()
    try:
        file_desc = pool.FindFileByName(fdp.name)
    except KeyError:
        file_desc = pool.AddSerializedFile(fdp.SerializeToString())

    tx_cls = message_factory.GetMessageClass(file_desc.message_types_by_name["FinSphereTransaction"])
    batch_cls = message_factory.GetMessageClass(file_desc.message_types_by_name["FinSphereStatementBatch"])
    _PB_CLASSES = (tx_cls, batch_cls)
    return _PB_CLASSES


def serialize_transactions_avro(rows: Iterable[Dict[str, Any]]) -> bytes:
    """Serialize normalized transaction dicts into an Apache Avro binary container."""
    buf = io.BytesIO()
    writer = DataFileWriter(buf, DatumWriter(), FINSPHERE_AVRO_SCHEMA)
    for r in rows:
        writer.append(
            {
                "tx_ref": str(r.get("tx_ref") or ""),
                "tx_timestamp": str(r.get("tx_timestamp") or ""),
                "amount": float(r.get("amount") or 0.0),
                "currency": str(r.get("currency") or "BDT"),
                "tx_type": str(r.get("tx_type") or "Transfer"),
                "sender_name": str(r.get("sender_name") or ""),
                "recipient_name": str(r.get("recipient_name") or ""),
                "recipient_account": str(r.get("recipient_account") or ""),
                "source_institution": str(r.get("source_institution") or ""),
                "dest_institution": str(r["dest_institution"]) if r.get("dest_institution") else None,
                "status": str(r.get("status") or "Completed"),
                "ip_address": str(r["ip_address"]) if r.get("ip_address") else None,
                "location_label": str(r["location_label"]) if r.get("location_label") else None,
                "risk_score": float(r["risk_score"]) if r.get("risk_score") is not None else None,
                "risk_level": str(r["risk_level"]) if r.get("risk_level") else None,
            }
        )
    writer.flush()
    raw = buf.getvalue()
    writer.close()
    return raw


def parse_avro_rows(content: bytes) -> List[Dict[str, Any]]:
    """Deserialize an Apache Avro container file into raw transaction dicts."""
    try:
        reader = DataFileReader(io.BytesIO(content), DatumReader())
        rows = [dict(rec) for rec in reader if isinstance(rec, dict)]
        reader.close()
        return rows
    except Exception as exc:
        raise ValueError(f"Invalid Avro statement file: {exc}")


def serialize_transactions_protobuf(rows: Iterable[Dict[str, Any]]) -> bytes:
    """Serialize transaction dicts into FinSphereStatementBatch Protobuf wire bytes."""
    tx_cls, batch_cls = _get_protobuf_classes()
    batch = batch_cls()
    for r in rows:
        item = batch.transactions.add()
        item.tx_ref = str(r.get("tx_ref") or "")
        item.tx_timestamp = str(r.get("tx_timestamp") or "")
        item.amount = float(r.get("amount") or 0.0)
        item.currency = str(r.get("currency") or "BDT")
        item.tx_type = str(r.get("tx_type") or "Transfer")
        item.sender_name = str(r.get("sender_name") or "")
        item.recipient_name = str(r.get("recipient_name") or "")
        item.recipient_account = str(r.get("recipient_account") or "")
        item.source_institution = str(r.get("source_institution") or "")
        item.dest_institution = str(r.get("dest_institution") or "")
        item.status = str(r.get("status") or "Completed")
        item.ip_address = str(r.get("ip_address") or "")
        item.location_label = str(r.get("location_label") or "")
        item.risk_score = float(r.get("risk_score") or 0.0)
        item.risk_level = str(r.get("risk_level") or "")
    _ = tx_cls  # explicit reference
    return batch.SerializeToString()


def parse_protobuf_rows(content: bytes) -> List[Dict[str, Any]]:
    """Deserialize FinSphereStatementBatch Protobuf wire bytes into transaction dicts."""
    _, batch_cls = _get_protobuf_classes()
    batch = batch_cls()
    try:
        batch.ParseFromString(content)
    except Exception as exc:
        raise ValueError(f"Invalid Protobuf wire payload: {exc}")
    if not batch.transactions:
        raise ValueError("Protobuf payload decoded zero FinSphereTransaction records.")

    rows: List[Dict[str, Any]] = []
    for item in batch.transactions:
        rows.append(
            {
                "tx_ref": item.tx_ref,
                "tx_timestamp": item.tx_timestamp,
                "amount": item.amount,
                "currency": item.currency or "BDT",
                "tx_type": item.tx_type or "Transfer",
                "sender_name": item.sender_name,
                "recipient_name": item.recipient_name,
                "recipient_account": item.recipient_account,
                "source_institution": item.source_institution,
                "dest_institution": item.dest_institution or None,
                "status": item.status or "Completed",
                "ip_address": item.ip_address or None,
                "location_label": item.location_label or None,
            }
        )
    return rows


def inspect_image_metadata(ext: str, content: bytes) -> Dict[str, Any]:
    """Inspect magic signature, pixel dimensions, and optional embedded receipt metadata cleanly."""
    meta: Dict[str, Any] = {"format": ext.lstrip(".").upper(), "width": None, "height": None, "embedded_json": None}
    if ext == ".png":
        if len(content) < 24 or not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Invalid PNG image signature.")
        width, height = struct.unpack(">II", content[16:24])
        meta["width"], meta["height"] = width, height
        # Parse PNG ancillary chunks for embedded structured receipt metadata (`tEXt` or `zTXt`)
        pos = 8
        while pos + 8 <= len(content):
            chunk_len = struct.unpack(">I", content[pos : pos + 4])[0]
            chunk_type = content[pos + 4 : pos + 8]
            data_start = pos + 8
            data_end = data_start + chunk_len
            if data_end + 4 > len(content):
                break
            chunk_data = content[data_start:data_end]
            if chunk_type == b"tEXt" and b"\x00" in chunk_data:
                key, val = chunk_data.split(b"\x00", 1)
                if key.lower() in (b"finsphere_tx", b"transaction", b"receipt_json"):
                    try:
                        meta["embedded_json"] = json.loads(val.decode("utf-8"))
                    except Exception:
                        pass
            elif chunk_type == b"zTXt" and b"\x00" in chunk_data:
                key, rest = chunk_data.split(b"\x00", 1)
                if len(rest) > 1 and key.lower() in (b"finsphere_tx", b"transaction", b"receipt_json"):
                    try:
                        raw_text = zlib.decompress(rest[1:]).decode("utf-8")
                        meta["embedded_json"] = json.loads(raw_text)
                    except Exception:
                        pass
            elif chunk_type == b"IEND":
                break
            pos = data_end + 4
        return meta

    if ext in (".jpg", ".jpeg"):
        if len(content) < 4 or not content.startswith(b"\xff\xd8\xff"):
            raise ValueError("Invalid JPEG image signature.")
        pos = 2
        while pos + 4 < len(content):
            if content[pos] != 0xFF:
                break
            marker = content[pos + 1]
            if marker in (0xD8, 0xD9):
                pos += 2
                continue
            if pos + 4 > len(content):
                break
            seg_len = struct.unpack(">H", content[pos + 2 : pos + 4])[0]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3) and pos + 9 <= len(content):
                height, width = struct.unpack(">HH", content[pos + 5 : pos + 9])
                meta["width"], meta["height"] = width, height
                break
            pos += 2 + seg_len
        return meta

    if ext == ".webp":
        if len(content) < 16 or not (content.startswith(b"RIFF") and content[8:12] == b"WEBP"):
            raise ValueError("Invalid WEBP image signature.")
        chunk_header = content[12:16]
        if chunk_header == b"VP8X" and len(content) >= 30:
            w = int.from_bytes(content[24:27], "little") + 1
            h = int.from_bytes(content[27:30], "little") + 1
            meta["width"], meta["height"] = w, h
        elif chunk_header == b"VP8 " and len(content) >= 30:
            w, h = struct.unpack("<HH", content[26:30])
            meta["width"], meta["height"] = w & 0x3FFF, h & 0x3FFF
        return meta

    raise ValueError("Unsupported image format.")


def _parse_vision_json_text(raw_text: str) -> List[Dict[str, Any]]:
    """Extract JSON transaction array/object cleanly from a multimodal LLM response."""
    cleaned = raw_text.strip()
    if "```" in cleaned:
        cleaned = cleaned.replace("```json", "").replace("```", "").strip()
    parsed = json.loads(cleaned)
    if isinstance(parsed, dict):
        if "transactions" in parsed and isinstance(parsed["transactions"], list):
            return [x for x in parsed["transactions"] if isinstance(x, dict)]
        return [parsed]
    if isinstance(parsed, list):
        return [x for x in parsed if isinstance(x, dict)]
    return []


async def extract_receipt_rows_with_vision(
    content: bytes,
    ext: str,
    settings: Any,
) -> List[Dict[str, Any]]:
    """Extract receipt transaction rows from PNG/JPEG/WEBP using embedded metadata or configured Vision LLM."""
    meta = inspect_image_metadata(ext, content)
    if meta.get("embedded_json"):
        emb = meta["embedded_json"]
        if isinstance(emb, dict):
            return [emb]
        if isinstance(emb, list):
            return [x for x in emb if isinstance(x, dict)]

    mime_map = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
    mime = mime_map.get(ext, "image/png")
    b64 = base64.b64encode(content).decode("ascii")
    prompt = (
        "Extract transaction fields from this bank or MFS payment receipt image as strict JSON "
        "array of objects with keys: tx_ref, date, amount, currency, tx_type, recipient, "
        "recipient_account, source_institution, status. Never invent missing numbers; return [] if unreadable."
    )

    # 1) Gemini Multimodal Vision
    if getattr(settings, "GEMINI_API_KEY", ""):
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
        )
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {"inline_data": {"mime_type": mime, "data": b64}},
                    ]
                }
            ]
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(url, json=payload)
            if resp.is_success:
                data = resp.json()
                text = (
                    data.get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                )
                rows = _parse_vision_json_text(text)
                if rows:
                    return rows

    # 2) OpenAI Vision
    if getattr(settings, "OPENAI_API_KEY", ""):
        url = f"{settings.OPENAI_BASE_URL.rstrip('/')}/chat/completions"
        headers = {"Authorization": f"Bearer {settings.OPENAI_API_KEY}"}
        payload = {
            "model": settings.OPENAI_MODEL,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                    ],
                }
            ],
            "temperature": 0,
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
            if resp.is_success:
                text = resp.json()["choices"][0]["message"]["content"]
                rows = _parse_vision_json_text(text)
                if rows:
                    return rows

    dims = f"{meta['width']}x{meta['height']}" if meta["width"] and meta["height"] else "verified pixels"
    raise ValueError(
        f"Image verified ({meta['format']} {dims}), but optical receipt OCR requires GEMINI_API_KEY "
        f"or OPENAI_API_KEY (or embedded PNG tEXt receipt JSON) to extract transaction fields without guessing."
    )
