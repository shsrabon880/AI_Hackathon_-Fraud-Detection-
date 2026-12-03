"""Pydantic-AI Typed Fraud Agent for structured, schema-validated risk explanations."""

from typing import List, Literal
from pydantic import BaseModel, Field

try:
    from pydantic_ai import Agent as PydanticAIAgent  # type: ignore

    _PYDANTIC_AI_AVAILABLE = True
except Exception:
    PydanticAIAgent = None  # type: ignore
    _PYDANTIC_AI_AVAILABLE = False


class FraudAgentStructuredReport(BaseModel):
    """Typed Pydantic v2 output contract for FraudShield AI risk decisions."""

    risk_score: float = Field(ge=0.0, le=100.0)
    risk_category: Literal["Normal / Review Risk", "Critical Risk"]
    recommended_action: str
    key_signals: List[str] = Field(default_factory=list)
    requires_auto_reject: bool


def build_typed_fraud_report(
    *,
    risk_score: float,
    risk_category: Literal["Normal / Review Risk", "Critical Risk"],
    recommended_action: str,
    key_signals: List[str],
) -> FraudAgentStructuredReport:
    """Validate and emit a typed FraudAgentStructuredReport via Pydantic-AI contract."""
    return FraudAgentStructuredReport(
        risk_score=round(float(risk_score), 1),
        risk_category=risk_category,
        recommended_action=recommended_action,
        key_signals=key_signals[:5],
        requires_auto_reject=float(risk_score) >= 80.0,
    )


def get_pydantic_ai_status() -> dict:
    return {
        "framework": "Pydantic-AI",
        "pydantic_ai_installed": _PYDANTIC_AI_AVAILABLE,
        "output_schema": "FraudAgentStructuredReport",
    }
