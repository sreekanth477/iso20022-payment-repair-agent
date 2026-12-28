# ISO 20022 Agentic Payment Repair & Exception Workbench

A governed, deterministic-first operations workbench for diagnosing, proposing repairs for, and reviewing failed ISO 20022 payment messages. It combines an eight-stage FastAPI pipeline with a Next.js maker-checker interface, state-aware safety gates, canonical XML comparison, audit export, and demo write-back artifacts.

> **Demo scope:** The included rules, fixtures, and directory matches are deterministic demo data. This repository does not call a live LLM, official schema registry, enterprise reference directory, or identity provider. Production use requires pinned ISO 20022 / CBPR+ schemas, authenticated reference data, sanctions screening, and operator identity services.

## Architecture

| Layer | Implementation | Purpose |
| --- | --- | --- |
| Safety gate | Deterministic Python | Blocks mutation for settled, unknown-state, and explicitly blocked payments. |
| Parsing and validation | Secure `lxml` parsing plus deterministic business rules | Checks message namespace, UETR, amount, currency, and required party data. |
| Repair proposal | Scoped, rule-specific XML patch | Produces a reviewable proposal with an XPath, confidence, citation, and rationale. |
| Release and audit | FastAPI controls and maker-checker enforcement | Enforces distinct operators and records chronological audit events. |

## Eight-stage pipeline

1. Ingest XML and payment metadata.
2. Parse and normalize the message with external entities, DTDs, and network access disabled.
3. Classify the exception and applicable rule.
4. Apply the safety gate. `SETTLED`, `UNKNOWN`, and blocked cases are not mutated and receive a `camt.110` investigation draft.
5. Apply a deterministic repair proposal when a configured rule matches. A Tier 1 candidate is routed to Tier 2 when the Kill Switch or Shadow Mode is active.
6. Re-validate the proposal and expose canonical two-space XML for display while retaining the original `raw_xml` unchanged.
7. Route cases by risk tier; Tier 2 decisions require different maker and checker IDs.
8. Persist the case and append pipeline and operator events to the audit timeline.

## Workbench features

- Governance KPIs, Dark/Light theme, server-backed Kill Switch and Shadow Mode controls, and demo reset.
- Exception queue with risk-tier filters and six seeded cases.
- Monaco XML diff with Side-by-Side/Inline toggle, Jump to Change, and matching editor theme.
- Live **Ingest XML** modal for `pacs.008.001.08` and `pain.001.001.09`, including three sample presets.
- Sticky Tier 2 Maker-Checker actions with inline four-eyes validation and an independently scrollable explainability panel.
- Three artifact viewers, audit timeline, and JSON audit-pack download. Approval persists the transaction write-back record and audit event; the ERP patch is presented as a demo artifact in the UI.
- Client error boundary and separate `.next-dev` output so a production build does not replace a running development server’s artifacts.

## Seeded demo cases

| Case | Scenario | Tier | Outcome |
| --- | --- | --- | --- |
| `CASE-01` | Combined street and building number | 2 · HITL | Proposes structured postal address elements. |
| `CASE-02` | Inactive BIC directory match | 1 · Auto | Proposes a verified BIC replacement. |
| `CASE-03` | Overlength remittance information | 2 · HITL | Proposes retaining the canonical invoice reference. |
| `CASE-04` | CHF decimal precision | 1 · Auto | Normalizes amount precision without changing value. |
| `CASE-05` | Ultimate debtor legal-name alignment | 2 · HITL | Proposes a legal-entity name correction with a CBPR+ citation. |
| `CASE-06` | Ambiguous sanctions match | 3 · Blocked | Leaves payment XML untouched and supplies a `camt.110` draft. |

## API

Interactive OpenAPI docs: `http://localhost:8000/docs`.

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/exceptions` | List cases, including raw and formatted XML fields. |
| `POST` | `/api/exceptions/ingest` | Validate metadata and process a new XML message through the pipeline. |
| `GET` | `/api/controls` | Read Kill Switch and Shadow Mode state. |
| `PUT` | `/api/controls` | Update either control. |
| `POST` | `/api/demo/reset` | Reset controls and re-seed the six canonical cases. |
| `POST` | `/api/exceptions/{uetr}/approve` | Approve a Tier 2 proposal; requires distinct `maker_id` and `checker_id`. |
| `POST` | `/api/exceptions/{uetr}/reject` | Reject a Tier 2 proposal and record the decision. |
| `GET` | `/api/audit/{uetr}` | Return the chronological audit pack for a payment. |

Duplicate UETRs are rejected during ingest. The API currently accepts `pacs.008.001.08` and `pain.001.001.09`; the six seeded repair fixtures are `pacs.008.001.08`.

## Local setup

### FastAPI backend

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Run the tests from `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

### Next.js frontend

```powershell
cd frontend
npm install
npm run dev -- --port 3000
```

Set `NEXT_PUBLIC_API_URL` when the API is not at its default `http://localhost:8000`:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

Build the production frontend with `npm run build` from `frontend/`.

## Production hardening

1. Pin and validate against official ISO 20022 and CBPR+ XSD editions.
2. Connect authenticated BIC, LEI, ERP, corridor, and sanctions reference services.
3. Integrate SSO/RBAC identities and signed maker-checker authorization.
4. Persist ERP write-back artifacts server-side and add retry/reconciliation workflows.
5. Extend case-management coverage for inbound `camt.110`, `camt.111`, and `camt.056` workflows.

## Author

**Sreekanth Yelam** — Banking Transformation & Consulting Leader (Trade Finance, Transaction Banking & Enterprise AI)

[LinkedIn](https://www.linkedin.com/in/sreekanth-yelam) · [GitHub](https://github.com/sreekanth477)
