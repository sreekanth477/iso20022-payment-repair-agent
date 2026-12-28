# ISO 20022 Payment Repair API

FastAPI service backing the Next.js operations workbench. Demo state and append-only audit events are stored in SQLite. Startup initializes the database and seeds six canonical cases when it is empty.

## Start

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py
```

The service listens on `http://localhost:8000`; OpenAPI documentation is at `/docs`. Set `PAYMENT_REPAIR_DB` to change the SQLite path. Set `CORS_ORIGINS` to a comma-separated list of approved frontend origins (defaults to local Next.js origins).

## API contracts

- `GET /api/exceptions`: array of exception objects consumed by `frontend/src/lib/api.ts`.
- `GET /api/controls`: `global_auto_repair_kill_switch`, `shadow_mode`, and `updated_at`.
- `PUT /api/controls`: partial update of the two boolean controls.
- `POST /api/demo/reset`: resets demo records, controls, and case audit history, then replays the six fixtures.
- `POST /api/exceptions/{uetr}/approve` and `/reject`: body `{ "maker_id": "...", "checker_id": "..." }`; operator identities must differ.
- `GET /api/audit/{uetr}`: chronological audit pack.

Payment XML is parsed with entity resolution, DTD loading, and network access disabled. The demo validator enforces pacs.008 namespace and message essentials, UETR identity, positive decimal settlement amount, currency, and creditor name. Production deployments should load and pin the applicable official ISO 20022 and CBPR+ XSD editions and connect policy checks to authenticated reference data and operator identity services. The included directory matches and exception rules are deterministic demonstration data.

Run `python -m pytest` from `backend/` for the API, pipeline, fixture, and control enforcement suite.
