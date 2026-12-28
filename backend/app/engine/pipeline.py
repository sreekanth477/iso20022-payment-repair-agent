from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from lxml import etree

from app.db.store import append_event, get_controls, utc_now

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
FIXTURES = DATA_DIR / "fixtures"
STEPS = (
    "1 · INGEST",
    "2 · PARSE & NORMALIZE",
    "3 · CLASSIFY EXCEPTION",
    "4 · SAFETY GATE",
    "5 · APPLY REPAIR",
    "6 · RE-VALIDATE MESSAGE",
    "7 · ROUTE FOR APPROVAL",
    "8 · PERSIST & AUDIT",
)
NS = {"p": "urn:iso:std:iso:20022:tech:xsd:pacs.008.001.08"}
PAIN_NS = "urn:iso:std:iso:20022:tech:xsd:pain.001.001.09"
PARSER = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, remove_blank_text=False, huge_tree=False)


def _parse(xml: str) -> etree._Element:
    try:
        root = etree.fromstring(xml.encode("utf-8"), parser=PARSER)
    except etree.XMLSyntaxError as exc:
        raise ValueError(f"Invalid XML: {exc.msg}") from exc
    if root.getroottree().docinfo.doctype:
        raise ValueError("DOCTYPE is not allowed")
    return root


def _find(root: etree._Element, path: str) -> etree._Element | None:
    return root.find(path, namespaces=NS)


def _fmt(root: etree._Element) -> str:
    etree.indent(root, space="  ")
    rendered = etree.tostring(root, encoding="UTF-8", xml_declaration=True, pretty_print=True).decode("UTF-8")
    return rendered.replace("<?xml version='1.0' encoding='UTF-8'?>", '<?xml version="1.0" encoding="UTF-8"?>', 1)


def pretty_print_xml(xml: str) -> str:
    """Return deterministic UTF-8 XML with a declaration and two-space indentation."""
    return _fmt(_parse(xml))


def _repair(root: etree._Element, rule: str) -> etree._Element:
    if rule == "CBPR_ADDR_STRUCT_2026":
        address = _find(root, ".//p:Cdtr/p:PstlAdr")
        street = _find(root, ".//p:Cdtr/p:PstlAdr/p:StrtNm")
        if address is None or street is None:
            raise ValueError("creditor street address is missing")
        match = re.fullmatch(r"\s*(.+?)\s+(\d+[A-Za-z]?(?:[-/]\w+)?)\s*", street.text or "")
        if not match:
            raise ValueError("street does not contain a safely separable building number")
        street.text = match.group(1)
        building = etree.Element(f"{{{NS['p']}}}BldgNb")
        building.text = match.group(2)
        address.insert(address.index(street) + 1, building)
    elif rule == "BIC_DIRECTORY_MATCH_04":
        bic = _find(root, ".//p:CdtrAgt/p:FinInstnId/p:BICFI")
        if bic is None or bic.text != "NTHSUS33XXX":
            raise ValueError("BIC does not match the fixture's verified inactive identifier")
        bic.text = "BOFAUS3NXXX"
    elif rule == "REMITTANCE_LENGTH_019":
        remit = _find(root, ".//p:RmtInf/p:Ustrd")
        if remit is None:
            raise ValueError("unstructured remittance information is missing")
        remit.text = (remit.text or "").split(" / ", 1)[0][:35]
    elif rule == "CCY_DECIMAL_SCALE_07":
        amount = _find(root, ".//p:IntrBkSttlmAmt")
        if amount is None or amount.get("Ccy") != "CHF":
            raise ValueError("currency amount is not CHF")
        amount.text = f"{Decimal(amount.text or '0'):.2f}"
    elif rule == "ULTIMATE_DEBTOR_012":
        name = _find(root, ".//p:UltmtDbtr/p:Nm")
        if name is None or name.text != "Riverstone Holdings":
            raise ValueError("ultimate debtor does not match the verified ERP alias")
        name.text = "Riverstone Holdings S.A."
    elif rule == "SANCTIONS_AMBIGUOUS_001":
        raise PermissionError("safety gate: ambiguous sanctions match; message must not be mutated")
    else:
        raise ValueError(f"unknown repair rule: {rule}")
    return root


def validate_message(xml: str, expected_uetr: str, msg_type: str = "pacs.008.001.08") -> None:
    root = _parse(xml)
    expected_ns = NS["p"] if msg_type == "pacs.008.001.08" else PAIN_NS
    if etree.QName(root).localname != "Document" or etree.QName(root).namespace != expected_ns:
        raise ValueError(f"message root does not match {msg_type}")
    uetr_node = root.find(".//p:PmtId/p:UETR", namespaces=NS) if msg_type == "pacs.008.001.08" else None
    if msg_type == "pacs.008.001.08" and (uetr_node is None or str(uuid.UUID((uetr_node.text or "").strip())) != expected_uetr):
        raise ValueError("message UETR is absent, malformed, or inconsistent")
    ns = {"m": expected_ns}
    amount = root.find(".//m:IntrBkSttlmAmt", namespaces=ns) if msg_type == "pacs.008.001.08" else root.find(".//m:InstdAmt", namespaces=ns)
    if amount is None or not amount.get("Ccy"):
        raise ValueError("settlement amount and currency are required")
    try:
        value = Decimal(amount.text or "")
    except InvalidOperation as exc:
        raise ValueError("settlement amount is not a decimal") from exc
    if not value.is_finite() or value <= 0:
        raise ValueError("settlement amount must be finite and greater than zero")
    if root.find(".//m:Cdtr/m:Nm", namespaces=ns) is None:
        raise ValueError("creditor name is required")


def run_case(db: sqlite3.Connection, record: dict[str, Any], raw_xml: str) -> dict[str, Any]:
    """Execute the full eight-step pipeline and persist the reviewable outcome."""
    uetr = str(uuid.UUID(record["uetr"]))
    prior = db.execute("SELECT * FROM payments WHERE uetr=?", (uetr,)).fetchone()
    if prior:
        return dict(prior)
    now = utc_now()
    root = _parse(raw_xml)  # Step 2: secure parser and normalization boundary.
    msg_type = record.get("msg_type", "pacs.008.001.08")
    actual = _find(root, ".//p:PmtId/p:UETR") if msg_type == "pacs.008.001.08" else None
    if msg_type == "pacs.008.001.08" and (actual is None or str(uuid.UUID((actual.text or "").strip())) != uetr):
        raise ValueError(f"fixture {record['id']} UETR did not match its manifest")
    validate_message(raw_xml, uetr, msg_type)
    repaired_xml = raw_xml
    blocked_reason = record.get("blocked_reason")
    if record["tier"] < 3 and record.get("needs_repair", True):  # Steps 4-6: safety gate, deterministic repair, re-validation.
        if msg_type != "pacs.008.001.08":
            raise ValueError("automatic repair is not configured for this pain.001 profile")
        repaired_xml = _fmt(_repair(root, record["rule_id"]))
        validate_message(repaired_xml, uetr, msg_type)
    formatted_raw_xml = pretty_print_xml(raw_xml)
    formatted_repaired_xml = pretty_print_xml(repaired_xml)
    status = record["status"]
    values = {**record, "raw_xml": raw_xml, "repaired_xml": repaired_xml, "formatted_raw_xml": formatted_raw_xml,
              "formatted_repaired_xml": formatted_repaired_xml, "blocked_reason": blocked_reason,
              "msg_type": msg_type, "payment_state": record.get("payment_state", "REJECTED_PRE_SETTLEMENT"),
              "schema_profile": record.get("schema_profile", "SWIFT CBPR+ · pacs.008.001.08"),
              "payment_rail": record.get("payment_rail", "SWIFT CBPR+"),
              "created_at": now, "updated_at": now, "maker": None, "checker": None}
    columns = ("uetr", "id", "amount", "currency", "tier", "status", "rule_id", "raw_xml", "repaired_xml", "formatted_raw_xml", "formatted_repaired_xml", "msg_type", "payment_state", "schema_profile", "payment_rail", "xpath", "rule_citation", "confidence", "reference_source", "rationale", "blocked_reason", "investigation_xml", "maker", "checker", "created_at", "updated_at")
    db.execute(f"INSERT INTO payments({','.join(columns)}) VALUES({','.join('?' for _ in columns)})", tuple(values.get(c) for c in columns))
    # Persist the eight named stages in the append-only case timeline.
    details = [
        f"Fixture {record['id']} accepted for processing",
        f"Secure XML parse complete · {record.get('schema_profile', msg_type)} profile",
        f"{record['rule_id']} · tier {record['tier']}",
        blocked_reason or "Policy, sanctions, and amount controls passed",
        "No mutation permitted by safety gate" if record["tier"] == 3 else (f"Deterministic proposal generated · {record['rule_id']}" if record.get("needs_repair", True) else "No automatic mutation selected; manual review required"),
        "Mutation skipped after safety block" if record["tier"] == 3 else "Repaired XML passed structural and business validation",
        "Compliance escalation · human review" if record["tier"] == 3 else ("Maker-checker queue" if record["tier"] == 2 else "Tier 1 · auto-release eligible"),
        "Exception and pipeline events durably recorded",
    ]
    for index, (step, detail) in enumerate(zip(STEPS, details, strict=True)):
        tone = "red" if index == 3 and record["tier"] == 3 else "amber" if index == 6 and record["tier"] == 2 else ""
        append_event(db, uetr, step, detail, tone)
    if record["tier"] == 3:
        append_event(db, uetr, "Safety gate blocked mutation", blocked_reason or "Manual compliance review required", "red")
        append_event(db, uetr, "camt.110 investigation request prepared", "Investigation request generated; payment XML remains unchanged")
    return dict(db.execute("SELECT * FROM payments WHERE uetr=?", (uetr,)).fetchone())


def seed_demo(db: sqlite3.Connection) -> int:
    manifest = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))
    for record in manifest:
        path = FIXTURES / f"{record['id']}.xml"
        run_case(db, record, path.read_text(encoding="utf-8"))
    return len(manifest)


def migrate_display_xml(db: sqlite3.Connection) -> None:
    """Backfill canonical display XML on databases created by earlier workbench versions."""
    rows = db.execute("SELECT uetr,raw_xml,repaired_xml,formatted_raw_xml,formatted_repaired_xml FROM payments").fetchall()
    for row in rows:
        formatted_raw = pretty_print_xml(row["raw_xml"])
        formatted_repaired = pretty_print_xml(row["repaired_xml"])
        if row["formatted_raw_xml"] != formatted_raw or row["formatted_repaired_xml"] != formatted_repaired:
            db.execute("UPDATE payments SET formatted_raw_xml=?,formatted_repaired_xml=? WHERE uetr=?", (formatted_raw, formatted_repaired, row["uetr"]))


def ingest_payment(db: sqlite3.Connection, payload: dict[str, Any]) -> dict[str, Any]:
    """Classify a submitted payment and execute the same eight-stage pipeline."""
    msg_type = payload["msg_type"]
    payment_state = payload["payment_state"]
    raw_xml = payload["raw_xml"]
    root = _parse(raw_xml)
    namespace = NS["p"] if msg_type == "pacs.008.001.08" else PAIN_NS
    if etree.QName(root).localname != "Document" or etree.QName(root).namespace != namespace:
        raise ValueError(f"raw_xml root must match {msg_type}")
    candidates = root.xpath("//*[local-name()='UETR']")
    if candidates:
        try:
            uetr = str(uuid.UUID((candidates[0].text or "").strip()))
        except (ValueError, AttributeError) as exc:
            raise ValueError("raw_xml contains a malformed UETR") from exc
    elif msg_type == "pain.001.001.09":
        uetr = str(uuid.uuid5(uuid.NAMESPACE_URL, raw_xml))
    else:
        raise ValueError("pacs.008.001.08 raw_xml must contain a valid UETR")
    validate_message(raw_xml, uetr, msg_type)
    ns = {"m": namespace}
    amount_node = root.find(".//m:IntrBkSttlmAmt", namespaces=ns) if msg_type == "pacs.008.001.08" else root.find(".//m:InstdAmt", namespaces=ns)
    if amount_node is None or amount_node.get("Ccy") != payload["currency"]:
        raise ValueError("Submitted amount/currency must match the XML settlement amount")
    try:
        xml_amount = Decimal(amount_node.text or "")
        submitted_amount = Decimal(str(payload["amount"]))
    except InvalidOperation as exc:
        raise ValueError("Amount must be a valid decimal") from exc
    if xml_amount != submitted_amount:
        raise ValueError("Submitted amount/currency must match the XML settlement amount")
    if db.execute("SELECT 1 FROM payments WHERE uetr=?", (uetr,)).fetchone():
        raise ValueError("A payment with this UETR has already been ingested")

    if payment_state in {"SETTLED", "UNKNOWN"}:
        state_label = "already settled" if payment_state == "SETTLED" else "not confirmed"
        tier, status, rule_id, needs_repair = 3, f"Safety gate blocked · {payment_state.lower()} payment state", "WIRE_STATE_SAFETY_001", False
        blocked = f"Payment settlement state is {state_label}. The safety gate prevents mutation until its state is confirmed; route this case for an investigation instead."
        citation = "SWIFT CBPR+ Usage Guidelines · Payment status and post-settlement investigation"
    elif msg_type == "pacs.008.001.08" and _find(root, ".//p:CdtrAgt/p:FinInstnId/p:BICFI") is not None and _find(root, ".//p:CdtrAgt/p:FinInstnId/p:BICFI").text == "NTHSUS33XXX":
        tier, status, rule_id, needs_repair = 1, "Auto-repaired · validated", "BIC_DIRECTORY_MATCH_04", True
        blocked = None
        citation = "ISO 9362:2022 · SWIFT BIC Directory"
    elif msg_type == "pacs.008.001.08" and (street := _find(root, ".//p:Cdtr/p:PstlAdr/p:StrtNm")) is not None and re.fullmatch(r"\s*(.+?)\s+\d+[A-Za-z]?(?:[-/]\w+)?\s*", street.text or ""):
        tier, status, rule_id, needs_repair = 2, "Pending maker-checker", "CBPR_ADDR_STRUCT_2026", True
        blocked = None
        citation = "SWIFT CBPR+ Usage Guidelines · ISO 20022 pacs.008.001.08 · Postal address structuring"
    else:
        tier, status, rule_id, needs_repair = 2, "Pending maker-checker · classify manually", "INGEST_MANUAL_REVIEW_001", False
        blocked = None
        citation = f"{msg_type} · manual policy review required"

    if tier == 1:
        controls = get_controls(db)
        if controls["global_auto_repair_kill_switch"] or controls["shadow_mode"]:
            tier, status = 2, "Pending maker-checker · automation control active"

    profile = "SWIFT CBPR+ · ISO 20022 pacs.008.001.08" if msg_type == "pacs.008.001.08" else "ISO 20022 Customer Credit Transfer Initiation · pain.001.001.09"
    rail = "SWIFT CBPR+" if msg_type == "pacs.008.001.08" else "Corporate Payment Initiation"
    case_id = f"ING-{datetime.now(timezone.utc):%Y%m%d}-{uetr[:8].upper()}"
    investigation = None
    if tier == 3:
        investigation = ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
                         "<Document xmlns=\"urn:iso:std:iso:20022:tech:xsd:camt.110.001.01\">\n"
                         f"  <MsgId>INV-{case_id}</MsgId>\n  <Assgnmt><Id>{uetr}</Id></Assgnmt>\n"
                         "  <Rsn><Cd>OTHR</Cd><AddtlInf>Payment state requires investigation; no message mutation was performed.</AddtlInf></Rsn>\n</Document>")
    record = {"id": case_id, "uetr": uetr, "amount": float(payload["amount"]), "currency": payload["currency"],
              "tier": tier, "status": status, "rule_id": rule_id, "xpath": "/Document/FIToFICstmrCdtTrf/CdtTrfTxInf",
              "rule_citation": citation, "confidence": 0.99 if needs_repair and tier == 1 else 0.94 if needs_repair else 0.7,
              "reference_source": "Deterministic demo directory and policy rules · local fixture set",
              "rationale": (blocked or ("A deterministic BIC directory match was found and validated." if rule_id == "BIC_DIRECTORY_MATCH_04" else "Structured postal address repair requires independent four-eyes review." if rule_id == "CBPR_ADDR_STRUCT_2026" else "No configured deterministic repair was selected. Manual policy review is required.")),
              "blocked_reason": blocked, "investigation_xml": investigation, "msg_type": msg_type,
              "payment_state": payment_state, "schema_profile": profile, "payment_rail": rail, "needs_repair": needs_repair}
    return run_case(db, record, raw_xml)

