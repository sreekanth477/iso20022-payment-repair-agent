# ISO 20022 Operations Workbench

Next.js App Router workbench for payment exception triage, XML comparison, maker-checker approvals, write-back artifacts, and audit export.

## Run locally

```bash
npm install
npm run dev
```

Set `NEXT_PUBLIC_API_URL` to the FastAPI origin when it differs from `http://localhost:8000`:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

The workbench requests `GET /api/exceptions`, `GET /api/controls`, and `POST /api/demo/reset`. Control changes use `PUT /api/controls` with `global_auto_repair_kill_switch` and/or `shadow_mode`. Maker-checker decisions use the full payment UETR at `POST /api/exceptions/{uetr}/approve` or `/reject`, with `maker_id` and `checker_id` in the JSON body. Audit exports fetch `GET /api/audit/{uetr}`. The exceptions response is an array with `id`, `uetr`, `amount`, `currency`, `tier`, `status`, `rule_id`, `raw_xml`, `repaired_xml`, `xpath`, `rule_citation`, `confidence` (0–1), `reference_source`, `rationale`, and optional `blocked_reason`, `investigation_xml`, `maker`, and `checker` fields. When the exceptions API cannot be reached, six labeled preview cases keep the interface available. Decisions and toggles made in preview mode are local to the current session.

The XML comparison is read-only. The global kill switch and shadow mode disable local release actions. The API must independently enforce those controls and validate approval payloads before making production changes.
