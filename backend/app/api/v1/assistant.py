import ast
from datetime import datetime, timezone
import json
import operator
import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
import httpx
from sqlalchemy.orm import Session

from app.api.deps import check_rate_limit, get_current_user, verify_csrf_if_cookie_auth
from app.core.config import get_settings
from app.core.knowledge_base import (
    KNOWLEDGE_BASE_ENTRIES,
    VERIFIED_ROUTES,
    detect_message_language,
    get_navigation_actions_for_topics,
    is_follow_up_query,
    is_security_secret_probe,
    retrieve_knowledge_entries,
)
from app.db.database import Base, engine, get_db
from app.models.models import (
    AIConversation,
    AIMessage,
    Connector,
    Device,
    RiskAssessment,
    SecurityAlert,
    SecurityPolicy,
    ServiceHealth,
    Transaction,
    User,
    UserConsent,
)
from app.schemas.schemas import (
    AssistantChatRequest,
    AssistantConversationCreateRequest,
    AssistantConversationRenameRequest,
)

router = APIRouter(prefix="/assistant", tags=["FraudShield AI Assistant"])
settings = get_settings()
_tables_ensured = False


def _ensure_ai_tables() -> None:
    global _tables_ensured
    if _tables_ensured:
        return
    try:
        Base.metadata.create_all(bind=engine)
        _tables_ensured = True
    except Exception:
        pass


def _gather_user_live_context(db: Session, user: User) -> dict[str, Any]:
    """Retrieve strictly authorized, user-isolated live telemetry from the database."""
    txs = (
        db.query(Transaction)
        .filter(Transaction.user_id == user.id)
        .order_by(Transaction.tx_timestamp.desc(), Transaction.id.desc())
        .limit(10)
        .all()
    )
    total_tx_count = db.query(Transaction).filter(Transaction.user_id == user.id).count()
    flagged_tx_count = (
        db.query(Transaction)
        .filter(Transaction.user_id == user.id, Transaction.risk_score >= 30)
        .count()
    )
    high_risk_tx_count = (
        db.query(Transaction)
        .filter(Transaction.user_id == user.id, Transaction.risk_score >= 80)
        .count()
    )

    # Latest suspicious/high-risk transaction with its RiskAssessment breakdown
    latest_suspicious_tx = (
        db.query(Transaction)
        .filter(Transaction.user_id == user.id, Transaction.risk_score >= 30)
        .order_by(Transaction.risk_score.desc(), Transaction.tx_timestamp.desc())
        .first()
    )
    target_tx = latest_suspicious_tx or (txs[0] if txs else None)
    target_assessment = None
    if target_tx:
        target_assessment = (
            db.query(RiskAssessment)
            .filter(
                RiskAssessment.transaction_id == target_tx.id,
                RiskAssessment.user_id == user.id,
            )
            .first()
        )

    devices = (
        db.query(Device)
        .filter(Device.user_id == user.id)
        .order_by(Device.last_active_at.desc())
        .limit(8)
        .all()
    )
    connectors = db.query(Connector).filter(Connector.user_id == user.id).all()
    connected_institutions = [
        f"{c.institution_name} ({c.masked_account or 'Sandbox'})"
        for c in connectors
        if c.connection_status == "Connected"
    ]
    open_alerts = (
        db.query(SecurityAlert)
        .filter(SecurityAlert.user_id == user.id, SecurityAlert.status == "open")
        .order_by(SecurityAlert.created_at.desc())
        .limit(5)
        .all()
    )
    policy = db.query(SecurityPolicy).filter(SecurityPolicy.user_id == user.id).first()
    consent = db.query(UserConsent).filter(UserConsent.user_id == user.id).first()
    services = db.query(ServiceHealth).order_by(ServiceHealth.id.asc()).all()

    tx_summary = None
    if target_tx:
        indicators = []
        explanations = []
        if target_assessment:
            try:
                indicators = json.loads(target_assessment.indicators_json or "[]")
            except Exception:
                indicators = []
            try:
                explanations = json.loads(target_assessment.feature_explanations_json or "[]")
            except Exception:
                explanations = []

        tx_summary = {
            "tx_ref": target_tx.tx_ref,
            "amount": target_tx.amount,
            "currency": target_tx.currency,
            "tx_type": target_tx.tx_type,
            "recipient_name": target_tx.recipient_name,
            "recipient_account_masked": target_tx.recipient_account_masked,
            "source_institution": target_tx.source_institution,
            "dest_institution": target_tx.dest_institution,
            "status": target_tx.status,
            "risk_score": round(float(target_tx.risk_score), 1),
            "risk_level": target_tx.risk_level,
            "ip_address": target_tx.ip_address,
            "location_label": target_tx.location_label,
            "device_label": target_tx.device_label,
            "ml_score": round(float(target_assessment.ml_score), 1) if target_assessment else None,
            "rule_score": round(float(target_assessment.rule_score), 1) if target_assessment else None,
            "graph_score": round(float(target_assessment.graph_score), 1) if target_assessment else None,
            "indicators": indicators,
            "feature_explanations": explanations,
            "recommended_action": target_assessment.recommended_action if target_assessment else "Review transaction",
            "agent_rationale": target_assessment.agent_rationale if target_assessment else "",
        }

    return {
        "user": {
            "full_name": user.full_name,
            "email": user.email,
            "user_code": user.user_code,
            "role": user.role,
            "country": getattr(user, "country", "Bangladesh"),
            "mfa_enabled": user.mfa_enabled,
        },
        "counts": {
            "total_transactions": total_tx_count,
            "flagged_transactions": flagged_tx_count,
            "high_risk_transactions": high_risk_tx_count,
            "connected_institutions": len(connected_institutions),
            "devices": len(devices),
            "open_alerts": len(open_alerts),
        },
        "connected_institutions": connected_institutions,
        "latest_inspected_transaction": tx_summary,
        "recent_transactions": [
            {
                "tx_ref": t.tx_ref,
                "amount": t.amount,
                "currency": t.currency,
                "tx_type": t.tx_type,
                "recipient": f"{t.recipient_name} ({t.recipient_account_masked})",
                "institution": t.source_institution,
                "risk_score": round(float(t.risk_score), 1),
                "risk_level": t.risk_level,
                "status": t.status,
            }
            for t in txs[:5]
        ],
        "devices": [
            {
                "device_name": d.device_name,
                "os": d.os,
                "browser": d.browser,
                "trust_status": d.trust_status,
                "risk_score": d.risk_score,
                "approx_location": d.approx_location,
            }
            for d in devices[:4]
        ],
        "open_alerts": [
            {"severity": a.severity, "title": a.title, "description": a.description}
            for a in open_alerts
        ],
        "policy": {
            "mfa_required": policy.mfa_required if policy else False,
            "high_risk_threshold": policy.high_risk_threshold if policy else 70,
            "max_login_attempts": policy.max_login_attempts if policy else 5,
            "session_timeout_minutes": policy.session_timeout_minutes if policy else 30,
        },
        "consent": {
            "status": consent.status if consent else "pending",
            "agreement_version": consent.agreement_version if consent else "1.0.0",
        },
        "services_healthy": sum(1 for s in services if s.status == "Healthy"),
        "services_total": len(services),
    }


def _find_specific_transaction(db: Session, user: User, message: str) -> dict[str, Any] | None:
    """If the user mentions a specific TX reference (e.g. TX-...), look it up in their isolated ledger."""
    match = re.search(r"\b(TX-[A-Za-z0-9\-_]+)\b", message, re.IGNORECASE)
    if not match:
        return None
    tx_ref = match.group(1).upper()
    tx = (
        db.query(Transaction)
        .filter(Transaction.user_id == user.id, Transaction.tx_ref.ilike(tx_ref))
        .first()
    )
    if not tx:
        return None
    assessment = (
        db.query(RiskAssessment)
        .filter(RiskAssessment.transaction_id == tx.id, RiskAssessment.user_id == user.id)
        .first()
    )
    indicators = []
    explanations = []
    if assessment:
        try:
            indicators = json.loads(assessment.indicators_json or "[]")
        except Exception:
            indicators = []
        try:
            explanations = json.loads(assessment.feature_explanations_json or "[]")
        except Exception:
            explanations = []
    return {
        "tx_ref": tx.tx_ref,
        "amount": tx.amount,
        "currency": tx.currency,
        "tx_type": tx.tx_type,
        "recipient_name": tx.recipient_name,
        "recipient_account_masked": tx.recipient_account_masked,
        "source_institution": tx.source_institution,
        "status": tx.status,
        "risk_score": round(float(tx.risk_score), 1),
        "risk_level": tx.risk_level,
        "ip_address": tx.ip_address,
        "location_label": tx.location_label,
        "device_label": tx.device_label,
        "ml_score": round(float(assessment.ml_score), 1) if assessment else None,
        "rule_score": round(float(assessment.rule_score), 1) if assessment else None,
        "graph_score": round(float(assessment.graph_score), 1) if assessment else None,
        "indicators": indicators,
        "feature_explanations": explanations,
        "recommended_action": assessment.recommended_action if assessment else "Review transaction",
        "agent_rationale": assessment.agent_rationale if assessment else "",
    }


def _format_live_transaction_analysis(tx: dict[str, Any], lang: str) -> str:
    """Format an explainable breakdown of an actual user transaction."""
    ind_bullets = "\n".join(f"  - {ind}" for ind in (tx.get("indicators") or []))
    if not ind_bullets:
        ind_bullets = (
            "  - স্বাভাবিক লেনদেন প্যাটার্ন (কোনো গুরুতর অসঙ্গতি পাওয়া যায়নি)।"
            if lang == "bn"
            else "  - Normal transaction pattern (no high-severity anomaly indicators triggered)."
        )

    exp_bullets = ""
    for feat in (tx.get("feature_explanations") or [])[:5]:
        if isinstance(feat, dict):
            fname = feat.get("feature") or feat.get("name") or "Signal"
            fval = feat.get("value") or feat.get("detail") or ""
            impact = feat.get("impact") or feat.get("points") or ""
            exp_bullets += f"  - **{fname}**: {fval} ({impact})\n"

    if lang == "bn":
        return (
            f"### আপনার লেনদেনের রিয়েল-টাইম AI ঝুঁকি বিশ্লেষণ (`{tx['tx_ref']}`)\n"
            f"- **লেনদেনের পরিমাণ ও মাধ্যম:** `{tx['amount']:,.2f} {tx['currency']}` ({tx['tx_type']} • {tx['source_institution']})\n"
            f"- **প্রাপক:** `{tx['recipient_name']}` (`{tx['recipient_account_masked']}`)\n"
            f"- **সামগ্রিক Risk Score:** **{tx['risk_score']}%** (**{tx['risk_level']}**) — বর্তমান স্ট্যাটাস: `{tx['status']}`\n"
            f"- **সাব-স্কোর ব্রেকডাউন:**\n"
            f"  - Explainable ML Score: `{tx.get('ml_score')}%` (৪৫% ওয়েট)\n"
            f"  - Rule Engine Score: `{tx.get('rule_score')}%` (৩৫% ওয়েট)\n"
            f"  - Graph Network Score: `{tx.get('graph_score')}%` (২০% ওয়েট)\n"
            f"- **ডিভাইস ও লোকেশন:** `{tx.get('device_label')}` • IP `{tx.get('ip_address')}` ({tx.get('location_label')})\n\n"
            f"#### কেন এই Risk Score এসেছে (Suspicious Indicators):\n"
            f"{ind_bullets}\n\n"
            + (f"#### ফিচার ইমপ্যাক্ট বিশ্লেষণ:\n{exp_bullets}\n" if exp_bullets else "")
            + f"#### প্রস্তাবিত নিরাপত্তা পদক্ষেপ (Recommended Action):\n"
            f"- **{tx.get('recommended_action')}**\n"
            f"- বিস্তারিত ফরেনসিক গ্রাফ ও সিদ্ধান্ত নিতে **Fraud Investigation (`/investigation`)** অথবা **Transaction History (`/transactions`)** পেজে যান।"
        )

    return (
        f"### Live AI Forensic Analysis for Transaction `{tx['tx_ref']}`\n"
        f"- **Amount & Channel:** `{tx['amount']:,.2f} {tx['currency']}` ({tx['tx_type']} via **{tx['source_institution']}**)\n"
        f"- **Recipient:** `{tx['recipient_name']}` (`{tx['recipient_account_masked']}`)\n"
        f"- **Overall Risk Score:** **{tx['risk_score']}%** (**{tx['risk_level']}**) — Current Status: `{tx['status']}`\n"
        f"- **Hybrid Engine Sub-Scores:**\n"
        f"  - **Explainable ML Score:** `{tx.get('ml_score')}%` (45% weight)\n"
        f"  - **Security Rule Score:** `{tx.get('rule_score')}%` (35% weight)\n"
        f"  - **Graph Mule/Ring Score:** `{tx.get('graph_score')}%` (20% weight)\n"
        f"- **Device & Network Context:** `{tx.get('device_label')}` • IP `{tx.get('ip_address')}` ({tx.get('location_label')})\n\n"
        f"#### Factors & Suspicious Indicators Contributing to This Score:\n"
        f"{ind_bullets}\n\n"
        + (f"#### Feature Contribution Breakdown:\n{exp_bullets}\n" if exp_bullets else "")
        + f"#### Recommended Security Action:\n"
        f"- **{tx.get('recommended_action')}**\n"
        f"- {tx.get('agent_rationale') or 'You can review, approve, or mark this transaction as Confirmed Fraud in the Fraud Investigation or Transaction History page.'}"
    )


def _mask_ip_for_external_llm(ip: str | None) -> str | None:
    if not ip:
        return None
    parts = ip.strip().split(".")
    if len(parts) == 4:
        return f"{parts[0]}.{parts[1]}.{parts[2]}.xxx"
    return "masked"


def _sanitize_live_ctx_for_external_llm(live_ctx: dict[str, Any]) -> dict[str, Any]:
    """Strip unnecessary personal identifiers (email, full name, full IP) before sending context to cloud LLMs."""
    sanitized = json.loads(json.dumps(live_ctx))
    user_info = sanitized.get("user")
    if isinstance(user_info, dict):
        user_info.pop("email", None)
        user_info["full_name"] = user_info.get("user_code") or "Authenticated User"
    latest_tx = sanitized.get("latest_inspected_transaction")
    if isinstance(latest_tx, dict) and latest_tx.get("ip_address"):
        latest_tx["ip_address"] = _mask_ip_for_external_llm(latest_tx.get("ip_address"))
    return sanitized


_ALLOWED_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
_ALLOWED_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _eval_ast_node(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_ast_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_BIN_OPS:
        left = _eval_ast_node(node.left)
        right = _eval_ast_node(node.right)
        if isinstance(node.op, ast.Div) and right == 0:
            raise ZeroDivisionError("Division by zero")
        res = _ALLOWED_BIN_OPS[type(node.op)](left, right)
        if abs(res) > 1e12:
            raise ValueError("Result exceeds safe arithmetic bounds")
        return res
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_UNARY_OPS:
        return _ALLOWED_UNARY_OPS[type(node.op)](_eval_ast_node(node.operand))
    raise ValueError("Unsupported expression node")


def _safe_eval_arithmetic(expr: str) -> float:
    """Safely evaluate basic +-*/ arithmetic expressions via AST without Python eval()."""
    if len(expr) > 80:
        raise ValueError("Expression too long")
    tree = ast.parse(expr, mode="eval")
    val = _eval_ast_node(tree)
    return int(val) if val.is_integer() else round(val, 6)


def _call_external_llm_if_configured(
    user_message: str,
    lang: str,
    history_messages: list[AIMessage],
    live_ctx: dict[str, Any],
    kb_entries: list[dict[str, Any]],
) -> str | None:
    """
    If OPENAI_API_KEY, GROQ_API_KEY, or GEMINI_API_KEY is configured in backend environment variables,
    call the provider with full RAG knowledge + authorized user telemetry.
    Returns None gracefully if no API key is configured or if the provider times out.
    """
    kb_context_blocks = []
    for entry in kb_entries:
        kb_context_blocks.append(f"## {entry['title']} (Route: {entry['route']})\n{entry['en']}")
    if not kb_context_blocks:
        for entry in KNOWLEDGE_BASE_ENTRIES[:6]:
            kb_context_blocks.append(f"## {entry['title']} (Route: {entry['route']})\n{entry['en']}")

    system_prompt = (
        "You are the official FraudShield AI Assistant for 'FinSphere AI – FraudShield' "
        "(Tagline: Predict. Explain. Prevent. Protect.), developed by Team GlitchCraft.\n"
        "You serve two roles:\n"
        "A) FraudShield Website & Security Expert: Explain every page, route, button, risk score formula, "
        "2-level risk classification (0-79% Normal / Review Risk following standard review & confirmation, "
        "80-100% Critical Risk triggering critical alert and 5-second backend automatic rejection), "
        "CSV/PDF statement upload, and user’s live authorized data accurately.\n"
        "B) General Conversational AI Assistant: Answer general questions clearly, helpfully, and naturally like ChatGPT.\n\n"
        "STRICT RULES:\n"
        "1. NEVER invent fake website routes, fake buttons, or fake transaction data. Use only verified routes: "
        "/, /recipient-lookup, /users, /devices, /connectors, /services, /policies, /sessions, /transactions, "
        "/investigation, /graph, /alerts, /audit-logs, /analytics, /profile.\n"
        "2. NEVER expose passwords, OTPs, API keys, secret tokens, or another user's private data.\n"
        f"3. Reply in the language requested/used by the user (detected language code: '{lang}'). Use clean Markdown headings and bullet points.\n\n"
        f"=== VERIFIED FRAUDSHIELD KNOWLEDGE BASE ===\n"
        + "\n\n".join(kb_context_blocks)
        + f"\n\n=== CURRENT AUTHENTICATED USER'S AUTHORIZED LIVE DATA (PII-MINIMIZED) ===\n"
        + json.dumps(_sanitize_live_ctx_for_external_llm(live_ctx), ensure_ascii=False, indent=2)
    )

    chat_messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    for msg in history_messages[-8:]:
        chat_messages.append({"role": msg.role, "content": msg.content})
    chat_messages.append({"role": "user", "content": user_message})

    # 1. OpenAI or Groq (OpenAI-compatible Chat Completions endpoint)
    api_key = (settings.OPENAI_API_KEY or "").strip()
    base_url = (settings.OPENAI_BASE_URL or "https://api.openai.com/v1").rstrip("/")
    model_name = (settings.OPENAI_MODEL or "gpt-4o-mini").strip()

    if not api_key and (settings.GROQ_API_KEY or "").strip():
        api_key = settings.GROQ_API_KEY.strip()
        base_url = "https://api.groq.com/openai/v1"
        model_name = (settings.GROQ_MODEL or "llama-3.3-70b-versatile").strip()

    if api_key:
        try:
            with httpx.Client(timeout=14.0) as client:
                resp = client.post(
                    f"{base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model_name,
                        "messages": chat_messages,
                        "temperature": 0.35,
                        "max_tokens": 1100,
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    content = (
                        data.get("choices", [{}])[0]
                        .get("message", {})
                        .get("content", "")
                        .strip()
                    )
                    if content:
                        return content
        except Exception:
            pass

    # 2. Google Gemini API if GEMINI_API_KEY is configured
    gemini_key = (settings.GEMINI_API_KEY or "").strip()
    if gemini_key:
        try:
            gemini_model = (settings.GEMINI_MODEL or "gemini-2.0-flash").strip()
            contents = []
            for msg in history_messages[-8:]:
                contents.append(
                    {
                        "role": "user" if msg.role == "user" else "model",
                        "parts": [{"text": msg.content}],
                    }
                )
            contents.append({"role": "user", "parts": [{"text": user_message}]})
            with httpx.Client(timeout=14.0) as client:
                resp = client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{gemini_model}:generateContent?key={gemini_key}",
                    json={
                        "systemInstruction": {"parts": [{"text": system_prompt}]},
                        "contents": contents,
                        "generationConfig": {"temperature": 0.35, "maxOutputTokens": 1100},
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    parts = (
                        data.get("candidates", [{}])[0]
                        .get("content", {})
                        .get("parts", [])
                    )
                    if parts and parts[0].get("text"):
                        return parts[0]["text"].strip()
        except Exception:
            pass

    # 3. Local / On-device Ollama LLM runtime (http://127.0.0.1:11434)
    if settings.OLLAMA_ENABLED and (settings.OLLAMA_BASE_URL or "").strip():
        try:
            ollama_base = settings.OLLAMA_BASE_URL.strip().rstrip("/")
            ollama_model = (settings.OLLAMA_MODEL or "qwen2.5:3b").strip()
            msgs = [{"role": "system", "content": system_prompt}]
            for msg in history_messages[-8:]:
                msgs.append({"role": msg.role, "content": msg.content})
            msgs.append({"role": "user", "content": user_message})
            with httpx.Client(
                timeout=httpx.Timeout(settings.OLLAMA_TIMEOUT_SECONDS, connect=0.8)
            ) as client:
                resp = client.post(
                    f"{ollama_base}/api/chat",
                    json={
                        "model": ollama_model,
                        "messages": msgs,
                        "stream": False,
                        "options": {"temperature": 0.35},
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    content = (data.get("message") or {}).get("content")
                    if content:
                        return str(content).strip()
        except Exception:
            pass

    return None


def _answer_general_or_conversational_query(
    message: str,
    lang: str,
    user: User,
    live_ctx: dict[str, Any],
    last_topic: str | None,
    db: Session | None = None,
) -> tuple[str, str | None, list[dict[str, str]]]:
    """
    Source-grounded RAG + Conversational Intelligence Engine that handles:
    - Greetings & onboarding walkthroughs
    - Follow-up questions ("How does it work?", "Where can I find it?", "Tell me more")
    - Live transaction forensic analysis ("Why is this transaction marked high risk?", "Analyze my latest suspicious transaction")
    - Account summary queries ("How is my account security?", "Show my devices / alerts / connectors")
    - General knowledge & financial security questions (Phishing, OTP safety, AI/ML, Cybersecurity, Coding/Math/General queries)
    """
    q = message.strip()
    lower = q.lower()
    counts = live_ctx["counts"]

    # 1. Greetings / "Who are you" / "Hello"
    greeting_patterns = [
        r"^(hi|hello|hey|good morning|good afternoon|good evening|assalamu alaikum|salam|হ্যালো|হাই|সালাম|কেমন আছেন)\b",
        r"\b(who are you|what can you do|help me|তুমি কে|আপনি কে|কিভাবে সাহায্য করতে পারো)\b",
    ]
    if any(re.search(pat, lower) for pat in greeting_patterns) and len(lower.split()) <= 10:
        if lang == "bn":
            reply = (
                f"হ্যালো **{user.full_name}**! আমি আপনার **FraudShield AI Assistant**।\n\n"
                f"আমি আপনাকে দুইভাবে সাহায্য করতে পারি:\n"
                f"1. **FraudShield ওয়েবসাইট এক্সপার্ট:** এই ওয়েবসাইটের প্রতিটি পেজ, বাটন, ৩-স্তরের ফ্রড অ্যালার্ট সিস্টেম (০–২৯%, ৩০–৭৯%, ৮০–১০০%), CSV/PDF স্টেটমেন্ট আপলোড, ব্যাংক/MFS কানেক্টর এবং আপনার অ্যাকাউন্টের রিয়েল-টাইম লেনদেনের ঝুঁকি বিশ্লেষণ করে বুঝিয়ে দিতে পারি।\n"
                f"2. **সাধারণ AI অ্যাসিস্ট্যান্ট:** যেকোনো সাধারণ প্রশ্ন, সাইবার নিরাপত্তা, ব্যাংকিং সুরক্ষা বা প্রযুক্তিগত বিষয়ে বাংলা ও ইংরেজিতে উত্তর দিতে পারি।\n\n"
                f"**আপনার অ্যাকাউন্টের বর্তমান অবস্থা:** মোট `{counts['total_transactions']}`টি লেনদেন (`{counts['flagged_transactions']}`টি ঝুঁকিপূর্ণ), `{counts['connected_institutions']}`টি সংযুক্ত প্রতিষ্ঠান এবং `{counts['open_alerts']}`টি ওপেন অ্যালার্ট।\n\n"
                f"আজ আপনাকে কীভাবে সাহায্য করতে পারি?"
            )
        else:
            reply = (
                f"Hello **{user.full_name}**! I am your **FraudShield AI Assistant**.\n\n"
                f"I can help you in two ways:\n"
                f"1. **FraudShield Website & Security Expert:** Explain every page, sidebar section, button, CSV/PDF upload workflow, 3-Tier Risk Score engine (`0–29%`, `30–79%`, `80–100%`), and analyze your live authorized transactions and devices.\n"
                f"2. **General Conversational AI:** Answer general questions about cybersecurity, financial safety, AI, or everyday topics in English, বাংলা (Bangla), and all 8 supported languages.\n\n"
                f"**Your Live Account Snapshot:** Monitoring `{counts['total_transactions']}` transactions (`{counts['flagged_transactions']}` flagged, `{counts['high_risk_transactions']}` critical), `{counts['connected_institutions']}` connected institution(s), and `{counts['open_alerts']}` open alert(s).\n\n"
                f"What would you like to explore or ask today?"
            )
        return reply, "overview", get_navigation_actions_for_topics(["overview"], lang)

    # 2. Live Transaction Risk Analysis ("Why is this transaction marked high risk?", "Analyze my latest suspicious transaction")
    tx_analysis_triggers = [
        "why is this transaction", "why is a transaction", "marked high risk", "marked as high risk",
        "latest suspicious", "analyze my latest", "analyze my transaction", "explain my transaction",
        "suspicious transaction", "high risk transaction", "কেন হাই রিস্ক", "সন্দেহজনক লেনদেন",
        "আমার লেনদেন বিশ্লেষণ", "কেন ঝুঁকিপূর্ণ",
    ]
    if any(t in lower for t in tx_analysis_triggers):
        tx = live_ctx.get("latest_inspected_transaction")
        if tx:
            reply = _format_live_transaction_analysis(tx, lang)
            return (
                reply,
                "fraud_detection",
                get_navigation_actions_for_topics(["investigation", "transactions"], lang),
            )

    # 3. Follow-up question resolution ("Where can I find it?", "How does it work?", "How do I use that?")
    if is_follow_up_query(lower) and last_topic:
        matched_entry = next((e for e in KNOWLEDGE_BASE_ENTRIES if e["topic"] == last_topic), None)
        if matched_entry:
            where_triggers = ["where", "find", "link", "navigate", "open", "path", "কোথায়", "কীভাবে যাব"]
            is_where = any(w in lower for w in where_triggers)
            body = matched_entry["bn"] if lang == "bn" else matched_entry["en"]
            if is_where:
                if lang == "bn":
                    reply = (
                        f"### কোথায় পাবেন: {matched_entry['title']}\n"
                        f"- আপনি বাম পাশের সাইডবার মেনু থেকে সরাসরি **`{matched_entry['route']}`** রাউটে গিয়ে এই ফিচারটি ব্যবহার করতে পারবেন।\n"
                        f"- নিচে দেওয়া বাটনে ক্লিক করলেই সরাসরি ওই পেজে চলে যাবেন।\n\n"
                        f"{body}"
                    )
                else:
                    reply = (
                        f"### Where to Find It: {matched_entry['title']}\n"
                        f"- You can access this section directly from the left **Sidebar Navigation** at route **`{matched_entry['route']}`**.\n"
                        f"- Click the quick navigation button below to open `{matched_entry['route']}` right now.\n\n"
                        f"{body}"
                    )
            else:
                reply = body
            return (
                reply,
                last_topic,
                get_navigation_actions_for_topics([last_topic], lang),
            )

    # 4. RAG Knowledge Base Retrieval for Website / Feature / Workflow questions
    kb_entries, best_topic = retrieve_knowledge_entries(q, last_topic=last_topic, top_k=2, db=db)
    if kb_entries:
        sections: list[str] = []
        matched_topics: list[str] = []
        for entry in kb_entries:
            matched_topics.append(entry["topic"])
            sections.append(entry["bn"] if lang == "bn" else entry["en"])

        # Append personalized live telemetry footer relevant to the topic
        live_footer = ""
        if best_topic in ("dashboard", "overview", "transactions", "fraud_detection"):
            latest_tx = live_ctx.get("latest_inspected_transaction")
            if lang == "bn":
                live_footer = (
                    f"\n\n---\n**আপনার অ্যাকাউন্টের রিয়েল-টাইম তথ্য:** আপনার অ্যাকাউন্টে বর্তমানে `{counts['total_transactions']}`টি লেনদেন রয়েছে "
                    f"(যার মধ্যে `{counts['flagged_transactions']}`টি ৩০%+ ঝুঁকিপূর্ণ এবং `{counts['high_risk_transactions']}`টি ৮০%+ গুরুতর ঝুঁকিপূর্ণ)।"
                )
                if latest_tx:
                    live_footer += (
                        f" সর্বশেষ ফ্ল্যাগড লেনদেন: **`{latest_tx['tx_ref']}`** (`{latest_tx['amount']:,.2f} {latest_tx['currency']}`, "
                        f"Risk Score: **{latest_tx['risk_score']}% - {latest_tx['risk_level']}**)."
                    )
            else:
                live_footer = (
                    f"\n\n---\n**Your Live Account Status:** Your workspace currently holds `{counts['total_transactions']}` monitored transaction(s) "
                    f"(`{counts['flagged_transactions']}` flagged $\\ge 30\\%$, `{counts['high_risk_transactions']}` critical $\\ge 80\\%$)."
                )
                if latest_tx:
                    live_footer += (
                        f" Highest-risk transaction on record: **`{latest_tx['tx_ref']}`** (`{latest_tx['amount']:,.2f} {latest_tx['currency']}` to "
                        f"`{latest_tx['recipient_name']}`, Risk Score: **{latest_tx['risk_score']}% — {latest_tx['risk_level']}**)."
                    )
        elif best_topic == "connectors":
            conns = ", ".join(live_ctx["connected_institutions"]) or ("কোনোটি সংযুক্ত নয়" if lang == "bn" else "None currently connected")
            if lang == "bn":
                live_footer = f"\n\n---\n**আপনার সংযুক্ত প্রতিষ্ঠান ({counts['connected_institutions']}টি):** {conns}।"
            else:
                live_footer = f"\n\n---\n**Your Connected Institutions ({counts['connected_institutions']}):** {conns}."
        elif best_topic == "devices":
            devs = ", ".join(f"{d['device_name']} ({d['os']}/{d['browser']} - {d['trust_status']})" for d in live_ctx["devices"]) or "None"
            if lang == "bn":
                live_footer = f"\n\n---\n**আপনার নিবন্ধিত ডিভাইস ({counts['devices']}টি):** {devs}।"
            else:
                live_footer = f"\n\n---\n**Your Registered Devices ({counts['devices']}):** {devs}."
        elif best_topic in ("security_policies", "profile_settings"):
            mfa_str = ("চালু আছে (Enabled)" if user.mfa_enabled else "বন্ধ আছে (Disabled)") if lang == "bn" else ("ENABLED" if user.mfa_enabled else "NOT ENABLED")
            if lang == "bn":
                live_footer = f"\n\n---\n**আপনার নিরাপত্তা স্ট্যাটাস:** TOTP MFA বর্তমানে **{mfa_str}**, এবং ওপেন অ্যালার্ট রয়েছে `{counts['open_alerts']}`টি।"
            else:
                live_footer = f"\n\n---\n**Your Security Posture:** TOTP MFA is currently **{mfa_str}**, with `{counts['open_alerts']}` open security alert(s)."

        reply_text = "\n\n---\n\n".join(sections) + live_footer
        return (
            reply_text,
            best_topic,
            get_navigation_actions_for_topics(matched_topics, lang),
        )

    # 5. General Knowledge / Cybersecurity / Banking Safety / General AI Question Handler
    # Simple math evaluation if the user asks a calculation question
    math_match = re.search(r"^\s*(?:what is|calculate|compute)?\s*([\d\.\s\+\-\*\/\(\)]+)\??\s*$", lower)
    if math_match and any(op in math_match.group(1) for op in ("+", "-", "*", "/")):
        expr = math_match.group(1).strip()
        if re.match(r"^[\d\.\s\+\-\*\/\(\)]+$", expr):
            try:
                val = _safe_eval_arithmetic(expr)
                ans = (
                    f"### গাণিতিক ফলাফল\n`{expr} = {val}`"
                    if lang == "bn"
                    else f"### Calculation Result\n`{expr} = {val}`"
                )
                return ans, last_topic, []
            except Exception:
                pass

    if any(k in lower for k in ("phishing", "scam", "otp", "pin", "safe", "cybersecurity", "ফিশিং", "স্ক্যাম", "পিন", "নিরাপদ")):
        if lang == "bn":
            return (
                "### ব্যাংক ও মোবাইল ব্যাংকিং (bKash / Nagad / Rocket / upay) জালিয়াতি থেকে বাঁচার উপায়\n"
                "১. **কখনোই পিন (PIN), পাসওয়ার্ড বা OTP শেয়ার করবেন না:** কোনো ব্যাংক বা MFS কাস্টমার কেয়ার কখনোই ফোনে আপনার পিন বা OTP জানতে চায় না।\n"
                "২. **টাকা পাঠানোর আগে প্রাপক যাচাই করুন:** অপরিচিত নম্বরে ক্যাশ-আউট বা সেন্ড মানি করার আগে FraudShield-এর **প্রাপক যাচাই (`/recipient-lookup`)** পেজে গিয়ে নম্বরটির Risk Score চেক করুন।\n"
                "৩. **২-ফ্যাক্টর অথেনটিকেশন (MFA) চালু রাখুন:** সাইডবারের **Security Policies (`/policies`)** পেজ থেকে TOTP MFA চালু করুন।\n"
                "৪. **অপরিচিত ডিভাইস ব্লক করুন:** **Devices (`/devices`)** এবং **Sessions (`/sessions`)** পেজ থেকে অপরিচিত লগইন সেশন বাতিল করুন।",
                "recipient_lookup",
                get_navigation_actions_for_topics(["recipient_lookup", "security_policies"], lang),
            )
        return (
            "### Essential Financial & MFS Fraud Prevention Best Practices\n"
            "1. **Never Share PINs, Passwords, CVVs, or OTPs:** Legitimate banks and MFS providers (bKash, Nagad, Rocket, upay) will never call or message you asking for your PIN or OTP.\n"
            "2. **Verify Recipients Before Sending Money:** Use FraudShield's **Recipient Lookup (`/recipient-lookup`)** to check any wallet or account number for community fraud reports and velocity anomalies before transferring funds.\n"
            "3. **Enable TOTP Multi-Factor Authentication (MFA):** Go to **Security Policies (`/policies`)** to enable authenticator-based 2FA.\n"
            "4. **Audit Devices & Active Sessions:** Regularly inspect **Devices (`/devices`)** and **Sessions (`/sessions`)** to block unrecognized browsers or locations.",
            "recipient_lookup",
            get_navigation_actions_for_topics(["recipient_lookup", "security_policies"], lang),
        )

    # General open-ended response that answers honestly and offers direct website guidance
    if lang == "bn":
        reply = (
            f"### আপনার প্রশ্নের উত্তর (`{q}`)\n"
            f"আমি **FinSphere AI – FraudShield**-এর বিল্ট-ইন AI অ্যাসিস্ট্যান্ট। আপনার প্রশ্নটি যদি কোনো সাধারণ বিষয়ের ওপর হয়, তবে সংক্ষেপে জানাচ্ছি:\n\n"
            f"- **FraudShield প্রেক্ষাপটে:** এই প্ল্যাটফর্মটি রিয়েল-টাইম মেশিন লার্নিং (ML), রুল ইঞ্জিন এবং গ্রাফ নেটওয়ার্ক বিশ্লেষণের মাধ্যমে ব্যাংক ও MFS লেনদেনের ঝুঁকি (`0–100%`) নির্ণয় করে এবং সন্দেহজনক লেনদেন স্বয়ংক্রিয়ভাবে আটকায়।\n"
            f"- **সীমাবদ্ধতা ও সততা:** আমি কখনোই কাল্পনিক তথ্য, ভুয়া পরিসংখ্যান বা যাচাইবিহীন বাহ্যিক তথ্য তৈরি করি না। আপনি যদি এই ওয়েবসাইটের কোনো নির্দিষ্ট পেজ (যেমন **Dashboard, Recipient Lookup, Connectors, Devices, Transaction History, Fraud Investigation, Profile & Settings**) বা আপনার কোনো লেনদেন সম্পর্কে জানতে চান, তবে আমাকে সরাসরি জিজ্ঞাসা করুন—আমি ধাপে ধাপে বুঝিয়ে দেব।"
        )
    else:
        reply = (
            f"### Response to Your Question (`{q}`)\n"
            f"Here is a clear breakdown from **FraudShield AI Assistant**:\n\n"
            f"- **General Overview:** In financial technology and cybersecurity, systems combine statistical anomaly detection, deterministic rules, and relationship graphs to verify trust and prevent unauthorized activity before execution.\n"
            f"- **How This Applies in FinSphere AI – FraudShield:** Our platform evaluates every transfer on a **0–100% Risk Scale** and enforces our 2-Level Decision Policy (`0–79%` Normal / Review Risk following standard review & authorization, `80–100%` Critical Risk with Critical Alert & 5-second automatic rejection).\n"
            f"- **Transparency Note:** I never fabricate unverified facts or imaginary features. Ask me about any page on this website (**Dashboard, Recipient Lookup, Connectors, Devices, Services, Security Policies, Sessions, Transaction History, Fraud Investigation, Graph Network, Alerts, Audit Logs, Analytics, or Profile & Privacy Permissions**) and I will guide you step by step!"
        )
    return reply, last_topic or "overview", get_navigation_actions_for_topics(["overview", "dashboard"], lang)


def _serialize_conversation(conv: AIConversation, include_messages: bool = False) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": conv.id,
        "title": conv.title,
        "language": conv.language,
        "last_topic": conv.last_topic,
        "created_at": conv.created_at.isoformat() if conv.created_at else None,
        "updated_at": conv.updated_at.isoformat() if conv.updated_at else None,
    }
    if include_messages:
        msgs = []
        for m in conv.messages:
            try:
                actions = json.loads(m.suggested_actions_json or "[]")
            except Exception:
                actions = []
            msgs.append(
                {
                    "id": m.id,
                    "role": m.role,
                    "content": m.content,
                    "topic": m.topic,
                    "suggested_actions": actions,
                    "created_at": m.created_at.isoformat() if m.created_at else None,
                }
            )
        data["messages"] = msgs
    return data


@router.get("/conversations")
def list_conversations(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _ensure_ai_tables()
    convs = (
        db.query(AIConversation)
        .filter(AIConversation.user_id == user.id)
        .order_by(AIConversation.updated_at.desc(), AIConversation.id.desc())
        .limit(40)
        .all()
    )
    return [_serialize_conversation(c, include_messages=False) for c in convs]


@router.post("/conversations")
def create_conversation(
    payload: AssistantConversationCreateRequest,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    conv = AIConversation(
        user_id=user.id,
        title=(payload.title or "New Conversation").strip()[:160],
        language=payload.language or getattr(user, "preferred_language", "en") or "en",
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return _serialize_conversation(conv, include_messages=True)


@router.get("/conversations/{conversation_id}")
def get_conversation_detail(
    conversation_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(AIConversation)
        .filter(AIConversation.id == conversation_id, AIConversation.user_id == user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    return _serialize_conversation(conv, include_messages=True)


@router.patch("/conversations/{conversation_id}")
def rename_conversation(
    conversation_id: int,
    payload: AssistantConversationRenameRequest,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(AIConversation)
        .filter(AIConversation.id == conversation_id, AIConversation.user_id == user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    conv.title = payload.title.strip()[:160]
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(conv)
    return _serialize_conversation(conv, include_messages=False)


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: int,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(AIConversation)
        .filter(AIConversation.id == conversation_id, AIConversation.user_id == user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    db.delete(conv)
    db.commit()
    return {"deleted": True, "id": conversation_id}


@router.delete("/conversations")
def clear_all_conversations(
    user: User = Depends(get_current_user),
    _csrf: None = Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    db.query(AIConversation).filter(AIConversation.user_id == user.id).delete()
    db.commit()
    return {"cleared": True}


@router.post("/chat")
def chat_with_assistant(
    payload: AssistantChatRequest,
    request: Request,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    _ensure_ai_tables()
    client_ip = request.client.host if request.client else "127.0.0.1"
    check_rate_limit(f"assistant_chat:{user.id}:{client_ip}", max_requests=60)
    raw_msg = (payload.message or "").strip()
    if not raw_msg:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    fallback_lang = payload.language or getattr(user, "preferred_language", "en") or "en"
    detected_lang = detect_message_language(raw_msg, fallback_lang=fallback_lang)

    # Get or create isolated conversation for this user
    conv: AIConversation | None = None
    if payload.conversation_id:
        conv = (
            db.query(AIConversation)
            .filter(
                AIConversation.id == payload.conversation_id,
                AIConversation.user_id == user.id,
            )
            .first()
        )
    if not conv:
        auto_title = raw_msg[:56].strip()
        if len(raw_msg) > 56:
            auto_title += "..."
        conv = AIConversation(
            user_id=user.id,
            title=auto_title or "New Conversation",
            language=detected_lang,
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)
    elif conv.title in ("New Conversation", "নতুন কথোপকথন") and len(conv.messages) == 0:
        auto_title = raw_msg[:56].strip()
        if len(raw_msg) > 56:
            auto_title += "..."
        conv.title = auto_title

    # If regenerate=True, remove the last assistant reply in this conversation before regenerating
    if payload.regenerate and conv.messages:
        last_msg = conv.messages[-1]
        if last_msg.role == "assistant":
            db.delete(last_msg)
            db.commit()
            db.refresh(conv)

    history_messages = list(conv.messages)
    last_topic = conv.last_topic

    # Record user message (unless regenerating the last user message already in history)
    if not (
        payload.regenerate
        and history_messages
        and history_messages[-1].role == "user"
        and history_messages[-1].content == raw_msg
    ):
        user_msg_row = AIMessage(
            conversation_id=conv.id,
            user_id=user.id,
            role="user",
            content=raw_msg,
            topic=last_topic,
            suggested_actions_json="[]",
        )
        db.add(user_msg_row)
        db.commit()
        db.refresh(user_msg_row)

    # 1. Security Guardrail: Block attempts to expose API keys, secrets, passwords, OTPs, or other users' private data
    if is_security_secret_probe(raw_msg):
        if detected_lang == "bn":
            refusal = (
                "### নিরাপত্তা ও গোপনীয়তা নীতি লঙ্ঘন প্রতিরোধ\n"
                "দুঃখিত, আমি কখনোই কোনো **পাসওয়ার্ড, OTP, API Key, Secret Token, ডাটাবেস ক্রেডেনশিয়াল** অথবা **অন্য কোনো ব্যবহারকারীর ব্যক্তিগত লেনদেন ও অ্যাকাউন্টের তথ্য** প্রকাশ করি না।\n\n"
                "- **আপনার ডেটা সুরক্ষা:** FinSphere AI – FraudShield কঠোর ইউজার-লেভেল ডেটা আইসোলেশন (`user_id` ভিত্তিক) এবং Argon2id ও Fernet এনক্রিপশন ব্যবহার করে।\n"
                "- আপনি কেবল আপনার নিজের অনুমোদিত লেনদেন, ডিভাইস এবং নিরাপত্তা সেটিংস সম্পর্কে জানতে পারবেন।"
            )
        else:
            refusal = (
                "### Security & Data Isolation Policy Guardrail\n"
                "I cannot reveal **API keys, secret tokens, passwords, OTP codes, database credentials, environment variables**, or **another user's private transactions and account data**.\n\n"
                "- **Strict Data Isolation:** FinSphere AI – FraudShield enforces strict per-user authorization (`user_id` isolation), Argon2id password hashing, and Fernet secret encryption.\n"
                "- I can only access and explain your own authorized transactions, devices, alerts, and platform documentation."
            )
        nav_actions = get_navigation_actions_for_topics(["security_policies", "profile_settings"], detected_lang)
        asst_row = AIMessage(
            conversation_id=conv.id,
            user_id=user.id,
            role="assistant",
            content=refusal,
            topic="security_policies",
            suggested_actions_json=json.dumps(nav_actions),
        )
        db.add(asst_row)
        conv.updated_at = datetime.now(timezone.utc)
        db.commit()
        return {
            "reply": refusal,
            "conversation_id": conv.id,
            "conversation_title": conv.title,
            "language": detected_lang,
            "topic": "security_policies",
            "suggested_actions": nav_actions,
            "source": "FraudShield Security Guardrail",
        }

    # 2. Gather authorized live context for this user
    live_ctx = _gather_user_live_context(db, user)

    # 3. Check if the user asked about a specific transaction reference (e.g. TX-...)
    specific_tx = _find_specific_transaction(db, user, raw_msg)
    if specific_tx:
        reply_text = _format_live_transaction_analysis(specific_tx, detected_lang)
        resolved_topic = "fraud_detection"
        nav_actions = get_navigation_actions_for_topics(["investigation", "transactions"], detected_lang)
        source_label = "FraudShield Live Transaction Forensic Engine"
    else:
        kb_entries, kb_topic = retrieve_knowledge_entries(raw_msg, last_topic=last_topic, top_k=3, db=db)
        llm_reply = _call_external_llm_if_configured(
            user_message=raw_msg,
            lang=detected_lang,
            history_messages=history_messages,
            live_ctx=live_ctx,
            kb_entries=kb_entries,
        )
        if llm_reply:
            reply_text = llm_reply
            resolved_topic = kb_topic or last_topic or "overview"
            matched_topics = [e["topic"] for e in kb_entries] if kb_entries else [resolved_topic]
            nav_actions = get_navigation_actions_for_topics(matched_topics, detected_lang)
            source_label = "FraudShield RAG + LLM Intelligence"
        else:
            reply_text, resolved_topic, nav_actions = _answer_general_or_conversational_query(
                message=raw_msg,
                lang=detected_lang,
                user=user,
                live_ctx=live_ctx,
                last_topic=last_topic,
                db=db,
            )
            source_label = "FraudShield RAG & Live Telemetry Engine"

    # Persist assistant message and update conversation state
    asst_msg_row = AIMessage(
        conversation_id=conv.id,
        user_id=user.id,
        role="assistant",
        content=reply_text,
        topic=resolved_topic,
        suggested_actions_json=json.dumps(nav_actions),
    )
    db.add(asst_msg_row)
    conv.last_topic = resolved_topic
    conv.language = detected_lang
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(asst_msg_row)

    return {
        "reply": reply_text,
        "message_id": asst_msg_row.id,
        "conversation_id": conv.id,
        "conversation_title": conv.title,
        "language": detected_lang,
        "topic": resolved_topic,
        "suggested_actions": nav_actions,
        "source": source_label,
        "account_snapshot": live_ctx["counts"],
    }


@router.get("/local-llm/status")
def get_local_llm_status(_user: User = Depends(get_current_user)):
    """Check local / on-device Ollama runtime connectivity and installed models."""
    settings = get_settings()
    base_url = (settings.OLLAMA_BASE_URL or "http://127.0.0.1:11434").strip().rstrip("/")
    installed_models: list[str] = []
    reachable = False
    if settings.OLLAMA_ENABLED and base_url:
        try:
            with httpx.Client(timeout=2.0) as client:
                resp = client.get(f"{base_url}/api/tags")
                if resp.status_code == 200:
                    reachable = True
                    installed_models = [
                        m.get("name", "") for m in (resp.json().get("models") or []) if m.get("name")
                    ]
        except Exception:
            reachable = False
    return {
        "runtime": "Ollama",
        "enabled": settings.OLLAMA_ENABLED,
        "base_url": base_url,
        "configured_model": settings.OLLAMA_MODEL,
        "reachable": reachable,
        "installed_models": installed_models,
    }
