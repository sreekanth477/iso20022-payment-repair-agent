import json
from pathlib import Path
import pytest

from app.db import store
from app.engine.pipeline import STEPS, pretty_print_xml, seed_demo, validate_message


def test_six_canonical_fixtures_cover_eight_pipeline_steps(client):
    response = client.get("/api/exceptions")
    assert response.status_code == 200
    cases = response.json()
    assert len(cases) == 6
    assert {row["tier"] for row in cases} == {1, 2, 3}
    assert len(STEPS) == 8
    with store.connect() as db:
        for case in cases:
            events = db.execute("SELECT event FROM audit_events WHERE uetr=? ORDER BY sequence", (case["uetr"],)).fetchall()
            names = [row[0] for row in events]
            assert names[:8] == list(STEPS)


def test_repairs_change_only_the_rule_specific_fixture_field(client):
    cases = {row["id"]: row for row in client.get("/api/exceptions").json()}
    assert "<BldgNb>12</BldgNb>" in cases["CASE-01"]["repaired_xml"]
    assert "<BICFI>BOFAUS3NXXX</BICFI>" in cases["CASE-02"]["repaired_xml"]
    assert "INV-2026-00421</Ustrd>" in cases["CASE-03"]["repaired_xml"]
    assert "910000.00</IntrBkSttlmAmt>" in cases["CASE-04"]["repaired_xml"]
    assert "Riverstone Holdings S.A." in cases["CASE-05"]["repaired_xml"]
    blocked = cases["CASE-06"]
    assert blocked["repaired_xml"] == blocked["raw_xml"]
    assert "camt.110.001.01" in blocked["investigation_xml"]


def test_revalidation_rejects_wrong_uetr_and_external_entities():
    with pytest.raises(ValueError, match="UETR"):
        validate_message('<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pacs.008.001.08"/>', "550e8400-e29b-41d4-a716-446655440001")
    with pytest.raises(ValueError, match="DOCTYPE"):
        validate_message('<!DOCTYPE x [<!ENTITY y "z">]><Document xmlns="urn:iso:std:iso:20022:tech:xsd:pacs.008.001.08"><FIToFICstmrCdtTrf><CdtTrfTxInf><PmtId><UETR>550e8400-e29b-41d4-a716-446655440001</UETR></PmtId><IntrBkSttlmAmt Ccy="EUR">1.00</IntrBkSttlmAmt><Cdtr><Nm>&y;</Nm></Cdtr></CdtTrfTxInf></FIToFICstmrCdtTrf></Document>', "550e8400-e29b-41d4-a716-446655440001")


def test_demo_reset_is_idempotent_and_restores_all_fixtures(client):
    assert client.post("/api/exceptions/550e8400-e29b-41d4-a716-446655440001/approve", json={"maker_id":"M1","checker_id":"C2"}).status_code == 200
    assert client.put("/api/controls", json={"shadow_mode":True}).json()["shadow_mode"] is True
    for _ in range(2):
        result = client.post("/api/demo/reset")
        assert result.status_code == 200
        assert result.json()["exceptions"] == 6
        assert result.json()["controls"]["shadow_mode"] is False
    assert client.get("/api/exceptions").json()[0]["status"] == "Pending maker-checker"


def test_fixture_manifest_and_six_xml_files_are_present():
    base = Path(__file__).resolve().parents[1] / "data" / "fixtures"
    manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest) == 6
    assert {path.stem for path in base.glob("CASE-*.xml")} == {row["id"] for row in manifest}
    assert all(row["schema_profile"].startswith("SWIFT CBPR+") and row["payment_rail"] == "SWIFT CBPR+" for row in manifest)
    assert "EPC SCT Inst" not in manifest[4]["rule_citation"]


def test_pretty_print_xml_is_deterministic_and_canonicalizes_both_diff_sides(client):
    compact = '<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pacs.008.001.08"><FIToFICstmrCdtTrf><CdtTrfTxInf><IntrBkSttlmAmt Ccy="EUR">1.00</IntrBkSttlmAmt></CdtTrfTxInf></FIToFICstmrCdtTrf></Document>'
    pretty = pretty_print_xml(compact)
    assert pretty == pretty_print_xml(pretty)
    assert pretty.startswith('<?xml version="1.0" encoding="UTF-8"?>')
    assert "  <FIToFICstmrCdtTrf>" in pretty
    case = next(item for item in client.get("/api/exceptions").json() if item["id"] == "CASE-01")
    assert case["formatted_raw_xml"].startswith('<?xml version="1.0" encoding="UTF-8"?>')
    assert "<BldgNb>" not in case["formatted_raw_xml"]
    assert "<BldgNb>12</BldgNb>" in case["formatted_repaired_xml"]

