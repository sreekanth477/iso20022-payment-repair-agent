# ISO 20022 Agentic Payment Repair & Exception Workbench

A governed, hybrid deterministic-and-AI sidecar that diagnoses, repairs, and remediates failed cross-border ISO 20022 payment messages (pacs.008 / pain.001) with strict Maker-Checker controls, duplicate-payment prevention, and 3-way write-back.

## Key Capabilities
- **State-Aware Safety Gatekeeper:** Hard-blocks XML mutations on SETTLED or UNKNOWN payments and automatically drafts ISO 20022 camt.110 Investigation Requests.
- **Deterministic + Agentic Repair:** Combines lxml structural/business-rule validation with scoped AI patching (plus MOCK_LLM=true deterministic demo mode) and mandatory re-validation before release.
- **Risk-Tiered Routing & Governance:** Routes exceptions across Tier 1 (Auto-Repair), Tier 2 (Four-Eyes Maker-Checker HITL), and Tier 3 (Block & Investigate), with server-enforced Global Kill Switch and Shadow Mode.
- **3-Way Write-Back & Audit Pack:** Generates idempotent Transaction XML, ERP Master Data correction JSON, and downloadable chronological Audit Packs.

## Architecture
- **Backend (backend/):** Python 3.12, FastAPI, Pydantic v2, lxml, SQLite, pytest (11/11 passing).
- **Frontend (frontend/):** Next.js 15 (App Router), TypeScript, Tailwind CSS, Monaco Diff Editor.

## Quick Start
1. Backend: cd backend -> .\.venv\Scripts\Activate.ps1 -> uvicorn app.main:app --reload --port 8000
2. Frontend: cd frontend -> npm install -> npm run dev (http://localhost:3000)
