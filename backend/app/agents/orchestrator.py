from typing import Any, Dict, List

from app.ml.risk_engine import CRITICAL_RISK_THRESHOLD, classify_risk


def run_agentic_decision_workflow(
    *,
    ml_score: float,
    graph_score: float,
    ip_risk_score: float,
    device_trust_status: str,
    amount: float,
    feature_explanations: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Controlled Agentic Orchestration Pipeline:
    1. RiskAnalysisAgent -> fuses ML, Graph, IP, and Device signals.
    2. DecisionAgent -> enforces centralized 2-level classification (0-79% Normal / Review Risk, 80-100% Critical Risk).
    3. CommunicationAgent -> generates clear human-readable security guidance.

    GUARDRAIL: Auto-rejection applies only to FraudShield pending authorization; external bank/MFS holds
    depend on authorized provider API confirmation.
    """
    # Weighted ensemble score
    rule_score = 15.0
    if device_trust_status in ("suspicious", "blocked"):
        rule_score += 45.0
    elif device_trust_status == "unverified":
        rule_score += 20.0
    if ip_risk_score >= 70:
        rule_score += 30.0
    if amount >= 100000:
        rule_score += 15.0
    rule_score = min(100.0, rule_score)

    overall_score = round(min(100.0, (0.55 * ml_score) + (0.20 * graph_score) + (0.25 * rule_score)), 1)
    risk_level = classify_risk(overall_score)

    if overall_score < CRITICAL_RISK_THRESHOLD:
        recommended_action = "Normal / Review Workflow"
        notification_title = f"Transaction Update ({overall_score}% Normal / Review Risk)"
        top_drivers = ", ".join(f["label"] for f in feature_explanations[:2]) or "Routine signals"
        rationale = (
            f"Transaction scored {overall_score}/100 (Normal / Review Risk, 0–79%). "
            f"Key evaluated factors: {top_drivers}. Proceeds under standard review and authorization workflow without automatic rejection."
        )
    else:
        recommended_action = "Critical Alert & 5s Auto-Rejection"
        notification_title = f"FRAUD ALERT: Critical Risk ({overall_score}%)"
        top_drivers = ", ".join(f["label"] for f in feature_explanations[:3]) or "Multiple high-risk anomalies"
        rationale = (
            f"Critical fraud probability ({overall_score}/100, 80–100%) triggered by {top_drivers}. "
            "Automatic rejection initiated with 5-second countdown. Note: External bank/MFS holds depend on authorized provider API support."
        )

    return {
        "overall_score": overall_score,
        "risk_level": risk_level,
        "ml_score": ml_score,
        "graph_score": round(graph_score, 1),
        "rule_score": round(rule_score, 1),
        "recommended_action": recommended_action,
        "agent_rationale": rationale,
        "communication_preview": {
            "title": notification_title,
            "requires_human_approval": overall_score >= CRITICAL_RISK_THRESHOLD,
            "automated_bank_hold_executed": False,
        },
    }
