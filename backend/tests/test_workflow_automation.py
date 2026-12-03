from app.agents.orchestrator import get_orchestrator_engine_status, run_agentic_decision_workflow
from app.agents.pydantic_fraud_agent import build_typed_fraud_report, get_pydantic_ai_status
from app.core.config import get_settings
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
