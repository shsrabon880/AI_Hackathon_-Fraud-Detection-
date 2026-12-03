# AGENTS.md — FinSphere AI (FraudShield)

## Project Overview
FinSphere AI – FraudShield is a real-time financial fraud detection platform for digital banking and Bangladesh Mobile Financial Services (bKash, Nagad, Rocket, upay).

## Architecture & Stack
- **Frontend:** React 18, TypeScript, Tailwind CSS, Vite (`frontend/`), 8-language i18n (`en`, `bn`, `zh`, `fr`, `es`, `ru`, `ar` RTL, `de`), Dark/Light theme, Google Maps geolocation.
- **Backend:** FastAPI, SQLAlchemy, Pydantic v2 (`backend/`), Argon2id password hashing, JWT + TOTP MFA, SSE real-time notifications.
- **AI & Agentic Orchestration:**
  - **LangGraph** (`backend/app/agents/orchestrator.py`): 4-node stateful risk pipeline (`rule_evaluation_node` -> `risk_fusion_node` -> `decision_node` -> `communication_node`).
  - **Pydantic-AI** (`backend/app/agents/pydantic_fraud_agent.py`): Typed `FraudAgentStructuredReport` output schema.
  - **Local & Cloud LLMs** (`backend/app/api/v1/assistant.py`): Ollama (`http://127.0.0.1:11434`), OpenAI, Gemini, Groq, plus RAG fallback.
  - **Workflow Automation** (`backend/app/services/automation_dispatcher.py`): Non-blocking webhooks for n8n, Zapier, and Make.
  - **MCP Server** (`backend/app/mcp_server.py` & `backend/app/main.py`): Supports `stdio`, Streamable HTTP (`/mcp`), legacy SSE (`/sse`), and WebSocket (`/ws/mcp`).

## Risk Classification Policy (Strict)
All risk scoring and UI decisions MUST use the centralized 2-level policy:
- **0–79%:** `Normal / Review Risk` — Standard review and confirmation workflow.
- **80–100% (80% inclusive):** `Critical Risk` — Critical alert, 5-second countdown, and server-side `Auto-Rejected`.

## Security & Privacy Rules
- Never request, store, or log raw banking passwords, MFS PINs, card CVVs, or banking OTPs.
- Enforce strict user-level data isolation on transactions, devices, notifications, and consents.
- Never commit `.env` secrets or database files.

## Verification Commands
- Frontend: `cd frontend && npx tsc --noEmit && npm run build`
- Backend tests: `cd backend && pytest -q`
