def test_contracts_return_exact_ui_fields(client):
    rows = client.get("/api/exceptions").json()
    expected = {"id", "uetr", "amount", "currency", "tier", "status", "rule_id", "raw_xml", "repaired_xml", "formatted_raw_xml", "formatted_repaired_xml", "schema_profile", "payment_rail", "msg_type", "payment_state", "xpath", "rule_citation", "confidence", "reference_source", "rationale", "blocked_reason", "investigation_xml", "maker", "checker"}
    assert expected.issubset(rows[0])
    assert client.get("/api/controls").json()["global_auto_repair_kill_switch"] is False
    assert client.get("/api/audit/550e8400-e29b-41d4-a716-446655440001").json()["case_id"] == "CASE-01"


def test_maker_checker_requires_distinct_operators_and_tier_two(client):
    uetr = "550e8400-e29b-41d4-a716-446655440001"
    assert client.post(f"/api/exceptions/{uetr}/approve", json={"maker_id":"ops-1","checker_id":"OPS-1"}).status_code == 422
    response = client.post(f"/api/exceptions/{uetr}/approve", json={"maker_id":"ops-1","checker_id":"ops-2"})
    assert response.status_code == 200
    assert response.json()["status"] == "Released · maker-checker complete"
    assert client.get(f"/api/audit/{uetr}").json()["decision"] == "approved"
    assert client.post(f"/api/exceptions/{uetr}/approve", json={"maker_id":"ops-1","checker_id":"ops-2"}).status_code == 409
    tier_one = "7b2d191f-6821-4b1f-9aab-000000903ac8"
    assert client.post(f"/api/exceptions/{tier_one}/approve", json={"maker_id":"ops-1","checker_id":"ops-2"}).status_code == 409


def test_reject_is_a_distinct_audited_final_decision(client):
    uetr = "9b4c7113-c2b4-461d-bba8-0018182fea00"
    response = client.post(f"/api/exceptions/{uetr}/reject", json={"maker_id":"ops-5","checker_id":"ops-8"})
    assert response.status_code == 200
    audit = client.get(f"/api/audit/{uetr}").json()
    assert audit["decision"] == "rejected"
    assert audit["events"][-1]["title"] == "Maker-checker rejected"


def test_kill_switch_and_shadow_mode_are_enforced_server_side(client):
    uetr = "550e8400-e29b-41d4-a716-446655440001"
    body = {"maker_id":"ops-1","checker_id":"ops-2"}
    assert client.put("/api/controls", json={"global_auto_repair_kill_switch":True}).status_code == 200
    assert client.post(f"/api/exceptions/{uetr}/approve", json=body).status_code == 423
    assert client.put("/api/controls", json={"global_auto_repair_kill_switch":False,"shadow_mode":True}).status_code == 200
    assert client.post(f"/api/exceptions/{uetr}/approve", json=body).status_code == 423
    assert client.put("/api/controls", json={"shadow_mode":False}).status_code == 200
    assert client.post(f"/api/exceptions/{uetr}/approve", json=body).status_code == 200


def test_blocked_sanctions_case_cannot_be_approved_or_mutated(client):
    uetr = "e70f6227-03ca-42a8-a76a-000043c98300"
    response = client.post(f"/api/exceptions/{uetr}/approve", json={"maker_id":"ops-1","checker_id":"ops-2"})
    assert response.status_code == 409
    case = next(item for item in client.get("/api/exceptions").json() if item["uetr"] == uetr)
    assert case["raw_xml"] == case["repaired_xml"]
    assert case["blocked_reason"]


def test_unknown_uetr_and_bad_request_are_rejected(client):
    assert client.get("/api/audit/not-a-uetr").status_code == 404
    assert client.post("/api/exceptions/missing/approve", json={"maker_id":"same","checker_id":"same"}).status_code == 404
    assert client.put("/api/controls", json={"unexpected":True}).status_code == 422


def test_ingest_runs_pipeline_and_returns_canonical_xml(client):
    uetr = "aa000001-0000-4000-8000-000000000001"
    xml = f'''<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pacs.008.001.08"><FIToFICstmrCdtTrf><CdtTrfTxInf><PmtId><UETR>{uetr}</UETR></PmtId><IntrBkSttlmAmt Ccy="EUR">12.50</IntrBkSttlmAmt><Cdtr><Nm>Example Beneficiary</Nm><PstlAdr><StrtNm>Market Road 7</StrtNm></PstlAdr></Cdtr></CdtTrfTxInf></FIToFICstmrCdtTrf></Document>'''
    response = client.post("/api/exceptions/ingest", json={"msg_type":"pacs.008.001.08","payment_state":"REJECTED_PRE_SETTLEMENT","amount":12.5,"currency":"EUR","raw_xml":xml})
    assert response.status_code == 201, response.text
    case = response.json()
    assert case["rule_id"] == "CBPR_ADDR_STRUCT_2026"
    assert case["raw_xml"] == xml
    assert case["formatted_raw_xml"].startswith('<?xml version="1.0" encoding="UTF-8"?>')
    assert "  <FIToFICstmrCdtTrf>" in case["formatted_raw_xml"]
    assert "<BldgNb>7</BldgNb>" in case["formatted_repaired_xml"]
    assert case["formatted_raw_xml"] != case["formatted_repaired_xml"]
    assert len(client.get("/api/exceptions").json()) == 7


def test_ingest_blocks_settled_wire_without_mutating(client):
    xml = '''<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pacs.008.001.08"><FIToFICstmrCdtTrf><CdtTrfTxInf><PmtId><UETR>aa000004-0000-4000-8000-000000000004</UETR></PmtId><IntrBkSttlmAmt Ccy="USD">100</IntrBkSttlmAmt><Cdtr><Nm>Example Beneficiary</Nm></Cdtr></CdtTrfTxInf></FIToFICstmrCdtTrf></Document>'''
    response = client.post("/api/exceptions/ingest", json={"msg_type":"pacs.008.001.08","payment_state":"SETTLED","amount":100,"currency":"USD","raw_xml":xml})
    assert response.status_code == 201
    case = response.json()
    assert case["tier"] == 3
    assert case["repaired_xml"] == xml
    assert "camt.110" in case["investigation_xml"]


def test_ingest_blocks_unknown_state_without_mutating(client):
    xml = '''<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pacs.008.001.08"><FIToFICstmrCdtTrf><CdtTrfTxInf><PmtId><UETR>aa000005-0000-4000-8000-000000000005</UETR></PmtId><IntrBkSttlmAmt Ccy="USD">100</IntrBkSttlmAmt><Cdtr><Nm>Example Beneficiary</Nm><PstlAdr><StrtNm>Market Road 7</StrtNm></PstlAdr></Cdtr></CdtTrfTxInf></FIToFICstmrCdtTrf></Document>'''
    response = client.post("/api/exceptions/ingest", json={"msg_type":"pacs.008.001.08","payment_state":"UNKNOWN","amount":100,"currency":"USD","raw_xml":xml})
    assert response.status_code == 201
    case = response.json()
    assert case["tier"] == 3
    assert case["repaired_xml"] == xml
    assert "camt.110" in case["investigation_xml"]


def test_active_kill_switch_routes_tier_one_ingest_to_hitl(client):
    xml = '''<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pacs.008.001.08"><FIToFICstmrCdtTrf><CdtTrfTxInf><PmtId><UETR>aa000006-0000-4000-8000-000000000006</UETR></PmtId><IntrBkSttlmAmt Ccy="USD">100</IntrBkSttlmAmt><Cdtr><Nm>Example Beneficiary</Nm></Cdtr><CdtrAgt><FinInstnId><BICFI>NTHSUS33XXX</BICFI></FinInstnId></CdtrAgt></CdtTrfTxInf></FIToFICstmrCdtTrf></Document>'''
    assert client.put("/api/controls", json={"global_auto_repair_kill_switch":True}).status_code == 200
    response = client.post("/api/exceptions/ingest", json={"msg_type":"pacs.008.001.08","payment_state":"REJECTED_PRE_SETTLEMENT","amount":100,"currency":"USD","raw_xml":xml})
    assert response.status_code == 201
    case = response.json()
    assert case["tier"] == 2
    assert case["status"] == "Pending maker-checker · automation control active"
    assert "BOFAUS3NXXX" in case["repaired_xml"]

