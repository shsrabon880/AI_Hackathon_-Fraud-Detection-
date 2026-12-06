"""FinSphere AI - FraudShield MCP (Model Context Protocol) Server.

Exposes privacy-safe recipient phone intelligence and bank account risk lookup
tools over stdio, Streamable HTTP, SSE (legacy), and WebSocket transports.
"""

import argparse
import hmac
import json
from typing import Any

from mcp.server.mcpserver import MCPServer

from app.api.v1.recipient_intel import (
    CONSENTED_DEMO_PHONES,
    DEMO_BANK_ACCOUNTS,
    _normalize_bd_phone,
)
from app.core.config import get_settings
from app.core.security import decode_token
from app.db.database import SessionLocal
from app.models.models import UserSession

mcp = MCPServer("FinSphere-FraudShield-MCP")


def verify_mcp_bearer_token(token: str | None) -> bool:
    """Validate an MCP transport bearer credential against MCP_AUTH_TOKEN or an active JWT session."""
    raw = (token or "").strip()
    if not raw:
        return False
    settings = get_settings()
    configured = (settings.MCP_AUTH_TOKEN or "").strip()
    if configured and hmac.compare_digest(raw, configured):
        return True
    payload = decode_token(raw)
    if not payload or payload.get("type") != "access":
        return False
    jti = payload.get("jti")
    sub = payload.get("sub")
    if not jti or not sub:
        return False
    db = SessionLocal()
    try:
        session = (
            db.query(UserSession)
            .filter(
                UserSession.session_token_jti == jti,
                UserSession.user_id == int(sub),
                UserSession.status == "active",
            )
            .first()
        )
        return session is not None
    except Exception:
        return False
    finally:
        db.close()


@mcp.tool()
def lookup_recipient_phone(phone: str) -> dict:
    """Evaluate a Bangladeshi mobile number (01XXXXXXXXX or +8801XXXXXXXXX) for recipient risk.

    Never fabricates private identity or age for unconsented numbers.
    """
    parsed = _normalize_bd_phone(phone)
    if not parsed.get("is_valid"):
        return {
            "valid_format": False,
            "error": "Invalid Bangladeshi mobile number format. Expected 01XXXXXXXXX or +8801XXXXXXXXX.",
        }

    normalized = parsed["normalized_local"]
    operator = parsed.get("operator", "Unknown")
    demo = CONSENTED_DEMO_PHONES.get(normalized)
    if demo:
        return {
            "valid_format": True,
            "mobile_number": f"+88{normalized}",
            "operator": operator,
            "verified_name": demo.get("verified_name", demo.get("name", "Not Available")),
            "age": f"{demo.get('age', 'N/A')} years (Consented Demo)",
            "verification_status": demo.get("account_verification_status", demo.get("verification_status", "Verified")),
            "risk_score": demo.get("risk_score", 16),
            "risk_classification": demo.get("risk_classification", "Low Risk"),
            "data_source": "DEMO DATA (CONSENTED)",
        }

    return {
        "valid_format": True,
        "mobile_number": f"+88{normalized}",
        "operator": operator,
        "verified_name": "Not Available",
        "age": "Not Available",
        "verification_status": "Verification Unavailable",
        "risk_score": 20,
        "risk_classification": "Low Risk",
        "data_source": "Public Format & Carrier Validation Only",
    }


@mcp.tool()
def lookup_bank_account(bank_name: str, account_number: str) -> dict:
    """Check a Bangladeshi bank account number for verification status and risk indicators."""
    cleaned_acct = "".join(ch for ch in account_number if ch.isalnum())
    if len(cleaned_acct) < 6:
        return {"error": "Account number must contain at least 6 alphanumeric characters."}

    masked = f"{'*' * max(4, len(cleaned_acct) - 4)}{cleaned_acct[-4:]}"
    key = f"{bank_name.strip().lower()}::{cleaned_acct[-4:]}"
    demo = DEMO_BANK_ACCOUNTS.get(key)
    if demo:
        return {
            "bank_name": demo["bank_name"],
            "account_number_masked": masked,
            "verification_status": demo["verification_status"],
            "account_holder_name": demo["account_holder_name"],
            "risk_score": demo["risk_score"],
            "risk_classification": demo["risk_classification"],
            "data_source": "DEMO DATA",
        }

    return {
        "bank_name": bank_name,
        "account_number_masked": masked,
        "verification_status": "Verification Unavailable",
        "account_holder_name": "Not Available (Authorization Required)",
        "risk_score": 25,
        "risk_classification": "Low Risk",
        "data_source": "Format Check Only",
    }


@mcp.tool()
def list_supported_bd_banks() -> list[str]:
    """Return the list of supported Bangladeshi banks in FraudShield."""
    return [
        "City Bank",
        "Dutch-Bangla Bank Limited",
        "Dhaka Bank",
        "Islami Bank Bangladesh",
        "Trust Bank",
        "Eastern Bank Limited (EBL)",
        "BRAC Bank",
        "Bank Asia",
        "Prime Bank",
        "Standard Chartered Bangladesh",
    ]


_TOOL_REGISTRY = {
    "lookup_recipient_phone": {
        "fn": lookup_recipient_phone,
        "description": "Evaluate a Bangladeshi mobile number (01XXXXXXXXX or +8801XXXXXXXXX) for recipient risk.",
        "inputSchema": {
            "type": "object",
            "properties": {"phone": {"type": "string"}},
            "required": ["phone"],
        },
    },
    "lookup_bank_account": {
        "fn": lookup_bank_account,
        "description": "Check a Bangladeshi bank account number for verification status and risk indicators.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bank_name": {"type": "string"},
                "account_number": {"type": "string"},
            },
            "required": ["bank_name", "account_number"],
        },
    },
    "list_supported_bd_banks": {
        "fn": list_supported_bd_banks,
        "description": "Return the list of supported Bangladeshi banks in FraudShield.",
        "inputSchema": {"type": "object", "properties": {}},
    },
}


def handle_mcp_websocket_message(raw: str) -> str | None:
    """Handle a JSON-RPC 2.0 MCP message received over WebSocket."""
    try:
        req: dict[str, Any] = json.loads(raw)
    except json.JSONDecodeError:
        return json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})

    req_id = req.get("id")
    method = req.get("method", "")
    params = req.get("params") or {}

    if method == "notifications/initialized":
        return None
    if method == "ping":
        return json.dumps({"jsonrpc": "2.0", "id": req_id, "result": {}})
    if method == "initialize":
        return json.dumps({
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2025-03-26",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "FinSphere-FraudShield-MCP", "version": "1.0.0"},
            },
        })
    if method == "tools/list":
        tools = [
            {"name": name, "description": meta["description"], "inputSchema": meta["inputSchema"]}
            for name, meta in _TOOL_REGISTRY.items()
        ]
        return json.dumps({"jsonrpc": "2.0", "id": req_id, "result": {"tools": tools}})
    if method == "tools/call":
        name = params.get("name", "")
        args = params.get("arguments") or {}
        meta = _TOOL_REGISTRY.get(name)
        if not meta:
            return json.dumps({
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Unknown tool: {name}"},
            })
        if not isinstance(args, dict):
            return json.dumps({
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32602, "message": "Invalid tool arguments object."},
            })
        allowed_keys = set(meta.get("inputSchema", {}).get("properties", {}).keys())
        filtered_args = {k: v for k, v in args.items() if k in allowed_keys}
        try:
            result = meta["fn"](**filtered_args)
        except (TypeError, ValueError):
            return json.dumps({
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32602, "message": "Invalid tool parameter values."},
            })
        return json.dumps({
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"content": [{"type": "text", "text": json.dumps(result)}]},
        })

    return json.dumps({
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="FinSphere FraudShield MCP Server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http", "sse"],
        default="stdio",
        help="MCP transport mode",
    )
    args = parser.parse_args()
    mcp.run(transport=args.transport)
