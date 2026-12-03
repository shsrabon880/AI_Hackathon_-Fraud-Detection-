"""Outbound Workflow Automation Dispatcher for n8n, Zapier, and Make (Integromat).

Dispatches privacy-safe (masked account refs, zero raw credentials) critical fraud
and auto-rejection webhook events asynchronously so API latency stays minimal.
"""

from collections import deque
from datetime import datetime, timezone
import threading
from typing import Any, Deque, Dict, List

import httpx

from app.core.config import get_settings

_RECENT_DISPATCHES: Deque[Dict[str, Any]] = deque(maxlen=50)
_LOCK = threading.Lock()


def _configured_targets() -> Dict[str, str]:
    settings = get_settings()
    targets: Dict[str, str] = {}
    if settings.N8N_WEBHOOK_URL.strip():
        targets["n8n"] = settings.N8N_WEBHOOK_URL.strip()
    if settings.ZAPIER_WEBHOOK_URL.strip():
        targets["zapier"] = settings.ZAPIER_WEBHOOK_URL.strip()
    if settings.MAKE_WEBHOOK_URL.strip():
        targets["make"] = settings.MAKE_WEBHOOK_URL.strip()
    return targets


def _send_webhook(provider: str, url: str, payload: Dict[str, Any], timeout_s: float) -> None:
    status_label = "delivered"
    http_status = None
    error_msg = None
    try:
        resp = httpx.post(url, json=payload, timeout=timeout_s)
        http_status = resp.status_code
        if resp.status_code >= 400:
            status_label = "failed"
            error_msg = f"HTTP {resp.status_code}"
    except Exception as exc:
        status_label = "failed"
        error_msg = str(exc)[:180]

    with _LOCK:
        _RECENT_DISPATCHES.appendleft(
            {
                "provider": provider,
                "event_type": payload.get("event_type"),
                "tx_ref": payload.get("tx_ref"),
                "status": status_label,
                "http_status": http_status,
                "error": error_msg,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )


def dispatch_fraud_workflow_event(
    *,
    event_type: str,
    tx_ref: str,
    amount: float,
    currency: str,
    risk_score: float,
    risk_category: str,
    transaction_status: str,
    source_institution: str,
    recipient_masked: str = "****",
) -> List[str]:
    """Trigger configured n8n / Zapier / Make webhooks without blocking caller."""
    settings = get_settings()
    if not settings.WORKFLOW_AUTOMATION_ENABLED:
        return []

    targets = _configured_targets()
    if not targets:
        return []

    payload = {
        "platform": "FinSphere AI - FraudShield",
        "event_type": event_type,
        "tx_ref": tx_ref,
        "amount": amount,
        "currency": currency,
        "risk_score": round(float(risk_score), 1),
        "risk_category": risk_category,
        "transaction_status": transaction_status,
        "source_institution": source_institution,
        "recipient_masked": recipient_masked,
        "triggered_at": datetime.now(timezone.utc).isoformat(),
    }

    dispatched_providers: List[str] = []
    for provider, url in targets.items():
        dispatched_providers.append(provider)
        t = threading.Thread(
            target=_send_webhook,
            args=(provider, url, payload, settings.WORKFLOW_WEBHOOK_TIMEOUT_SECONDS),
            daemon=True,
        )
        t.start()
    return dispatched_providers


def get_workflow_automation_status() -> Dict[str, Any]:
    """Return status of configured workflow automation engines & recent deliveries."""
    from app.agents.orchestrator import get_orchestrator_engine_status

    settings = get_settings()
    targets = _configured_targets()
    with _LOCK:
        recent = list(_RECENT_DISPATCHES)[:15]

    return {
        "enabled": settings.WORKFLOW_AUTOMATION_ENABLED,
        "langgraph": get_orchestrator_engine_status(),
        "webhooks": [
            {"provider": "n8n", "configured": "n8n" in targets, "env_var": "N8N_WEBHOOK_URL"},
            {"provider": "zapier", "configured": "zapier" in targets, "env_var": "ZAPIER_WEBHOOK_URL"},
            {"provider": "make", "configured": "make" in targets, "env_var": "MAKE_WEBHOOK_URL"},
        ],
        "recent_dispatches": recent,
    }
