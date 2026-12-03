# CONVENTIONS.md — FinSphere AI (FraudShield)

## Coding Conventions
- **TypeScript / React (`frontend/src/`):**
  - Keep risk thresholds centralized in `src/utils/riskClassification.ts` (`CRITICAL_RISK_THRESHOLD = 80`).
  - All user-facing UI strings must support translation via `src/i18n/translations.ts` and `src/i18n/domTranslator.ts`.
  - Use CSS transitions/transforms for hover focus (`fs-focus-*`) and entry animations (`fs-vault-entering`), respecting `prefers-reduced-motion`.
- **Python / FastAPI (`backend/app/`):**
  - Keep risk classification centralized in `app/ml/risk_engine.py` (`classify_risk`, `classify_risk_decision`).
  - Use Pydantic v2 schemas for request/response validation and typed agent outputs (`FraudAgentStructuredReport`).
  - Mask account numbers and sensitive identifiers in logs, notifications, and outbound automation webhooks.
  - Write unit/integration tests under `backend/tests/` for new backend modules.
