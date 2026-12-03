"""LangGraph-powered Multi-Agent Fraud Decision & Orchestration Workflow."""

from typing import Any, Dict, List, TypedDict

from app.ml.risk_engine import CRITICAL_RISK_THRESHOLD, classify_risk

try:
    from langgraph.graph import END, StateGraph  # type: ignore

    _LANGGRAPH_AVAILABLE = True
    _LANGGRAPH_LOAD_ERROR = None
except Exception as exc:  # e.g., AppLocker/Application Control on unsigned C-extension DLLs
    StateGraph = None  # type: ignore
    END = None  # type: ignore
    _LANGGRAPH_AVAILABLE = False
    _LANGGRAPH_LOAD_ERROR = f"{type(exc).__name__}: {exc}"


class FraudDecisionState(TypedDict, total=False):
    ml_score: float
    graph_score: float
    ip_risk_score: float
    device_trust_status: str
    amount: float
    feature_explanations: List[Dict[str, Any]]
    rule_score: float
    overall_score: float
    risk_level: str
    recommended_action: str
    agent_rationale: str
    communication_preview: Dict[str, Any]
    workflow_trace: List[str]


def _rule_evaluation_node(state: FraudDecisionState) -> FraudDecisionState:
    rule_score = 15.0
    trust = state.get("device_trust_status", "trusted")
    if trust in ("suspicious", "blocked"):
        rule_score += 45.0
    elif trust == "unverified":
        rule_score += 20.0
    if float(state.get("ip_risk_score", 0.0)) >= 70:
        rule_score += 30.0
    if float(state.get("amount", 0.0)) >= 100000:
        rule_score += 15.0
    trace = list(state.get("workflow_trace") or [])
    trace.append("rule_evaluation_node")
    return {**state, "rule_score": min(100.0, rule_score), "workflow_trace": trace}


def _risk_fusion_node(state: FraudDecisionState) -> FraudDecisionState:
    ml_score = float(state.get("ml_score", 0.0))
    graph_score = float(state.get("graph_score", 0.0))
    rule_score = float(state.get("rule_score", 15.0))
    overall = round(min(100.0, (0.55 * ml_score) + (0.20 * graph_score) + (0.25 * rule_score)), 1)
    trace = list(state.get("workflow_trace") or [])
    trace.append("risk_fusion_node")
    return {**state, "overall_score": overall, "workflow_trace": trace}


def _decision_node(state: FraudDecisionState) -> FraudDecisionState:
    overall = float(state.get("overall_score", 0.0))
    risk_level = classify_risk(overall)
    trace = list(state.get("workflow_trace") or [])
    trace.append("decision_node")
    return {**state, "risk_level": risk_level, "workflow_trace": trace}


def _communication_node(state: FraudDecisionState) -> FraudDecisionState:
    overall = float(state.get("overall_score", 0.0))
    feature_explanations = state.get("feature_explanations") or []
    if overall < CRITICAL_RISK_THRESHOLD:
        recommended_action = "Normal / Review Workflow"
        notification_title = f"Transaction Update ({overall}% Normal / Review Risk)"
        top_drivers = ", ".join(f["label"] for f in feature_explanations[:2]) or "Routine signals"
        rationale = (
            f"Transaction scored {overall}/100 (Normal / Review Risk, 0–79%). "
            f"Key evaluated factors: {top_drivers}. Proceeds under standard review and authorization workflow without automatic rejection."
        )
    else:
        recommended_action = "Critical Alert & 5s Auto-Rejection"
        notification_title = f"FRAUD ALERT: Critical Risk ({overall}%)"
        top_drivers = ", ".join(f["label"] for f in feature_explanations[:3]) or "Multiple high-risk anomalies"
        rationale = (
            f"Critical fraud probability ({overall}/100, 80–100%) triggered by {top_drivers}. "
            "Automatic rejection initiated with 5-second countdown. Note: External bank/MFS holds depend on authorized provider API support."
        )

    trace = list(state.get("workflow_trace") or [])
    trace.append("communication_node")
    return {
        **state,
        "recommended_action": recommended_action,
        "agent_rationale": rationale,
        "communication_preview": {
            "title": notification_title,
            "requires_human_approval": overall >= CRITICAL_RISK_THRESHOLD,
            "automated_bank_hold_executed": False,
        },
        "workflow_trace": trace,
    }


def _build_compiled_graph():
    if not _LANGGRAPH_AVAILABLE or StateGraph is None:
        return None
    builder = StateGraph(FraudDecisionState)
    builder.add_node("rule_evaluation", _rule_evaluation_node)
    builder.add_node("risk_fusion", _risk_fusion_node)
    builder.add_node("decision", _decision_node)
    builder.add_node("communication", _communication_node)
    builder.set_entry_point("rule_evaluation")
    builder.add_edge("rule_evaluation", "risk_fusion")
    builder.add_edge("risk_fusion", "decision")
    builder.add_edge("decision", "communication")
    builder.add_edge("communication", END)
    return builder.compile()


_COMPILED_GRAPH = _build_compiled_graph()


def get_orchestrator_engine_status() -> Dict[str, Any]:
    return {
        "framework": "LangGraph",
        "langgraph_runtime_active": _COMPILED_GRAPH is not None,
        "nodes": ["rule_evaluation_node", "risk_fusion_node", "decision_node", "communication_node"],
        "fallback_reason": None if _COMPILED_GRAPH is not None else _LANGGRAPH_LOAD_ERROR,
    }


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
    Execute multi-agent risk evaluation using LangGraph StateGraph (or identical
    deterministic fallback node pipeline when binary C-extensions are restricted):
    1. rule_evaluation_node -> deterministic guardrails
    2. risk_fusion_node -> 0.55*ML + 0.25*Rule + 0.20*Graph
    3. decision_node -> 0-79% Normal/Review vs 80-100% Critical Risk
    4. communication_node -> explainable rationale & notification payload
    """
    initial_state: FraudDecisionState = {
        "ml_score": ml_score,
        "graph_score": graph_score,
        "ip_risk_score": ip_risk_score,
        "device_trust_status": device_trust_status,
        "amount": amount,
        "feature_explanations": feature_explanations,
        "workflow_trace": [],
    }

    if _COMPILED_GRAPH is not None:
        final_state = _COMPILED_GRAPH.invoke(initial_state)
        engine = "langgraph"
    else:
        s1 = _rule_evaluation_node(initial_state)
        s2 = _risk_fusion_node(s1)
        s3 = _decision_node(s2)
        final_state = _communication_node(s3)
        engine = "langgraph_compatible_stategraph"

    return {
        "overall_score": final_state["overall_score"],
        "risk_level": final_state["risk_level"],
        "ml_score": ml_score,
        "graph_score": round(graph_score, 1),
        "rule_score": round(float(final_state["rule_score"]), 1),
        "recommended_action": final_state["recommended_action"],
        "agent_rationale": final_state["agent_rationale"],
        "communication_preview": final_state["communication_preview"],
        "orchestrator_engine": engine,
        "workflow_trace": final_state.get("workflow_trace", []),
    }
