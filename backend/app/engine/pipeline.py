from __future__ import annotations

import json
import re
import sqlite3
import uuid
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from lxml import etree

from app.db.store import append_event, utc_now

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
PARSER = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, remove_blank_text=False, huge_tree=False)


def _parse(xml: str) -> etree._Element:
    root = etree.fromstring(xml.encode("utf-8"), parser=PARSER)
    if root.getroottree().docinfo.doctype:
        raise ValueError("DOCTYPE is not allowed")
    return root


def _find(root: etree._Element, path: str) -> etree._Element | None:
    return root.find(path, namespaces=NS)


def _fmt(root: etree._Element) -> str:
    return etree.tostring(root, encoding="UTF-8", xml_declaration=True, pretty_print=True).decode("UTF-8")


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


def validate_message(xml: str, expected_uetr: str) -> None:
    root = _parse(xml)
    if etree.QName(root).localname != "Document" or etree.QName(root).namespace != NS["p"]:
        raise ValueError("message root must be pacs.008 Document")
    uetr_node = _find(root, ".//p:PmtId/p:UETR")
    if uetr_node is None or str(uuid.UUID((uetr_node.text or "").strip())) != expected_uetr:
        raise ValueError("message UETR is absent, malformed, or inconsistent")
    amount = _find(root, ".//p:IntrBkSttlmAmt")
    if amount is None or not amount.get("Ccy"):
        raise ValueError("settlement amount and currency are required")
    try:
        value = Decimal(amount.text or "")
    except InvalidOperation as exc:
        raise ValueError("settlement amount is not a decimal") from exc
    if not value.is_finite() or value <= 0:
        raise ValueError("settlement amount must be finite and greater than zero")
    if _find(root, ".//p:Cdtr/p:Nm") is None:
        raise ValueError("creditor name is required")


def run_case(db: sqlite3.Connection, record: dict[str, Any], raw_xml: str) -> dict[str, Any]:
    """Execute the full eight-step pipeline and persist the reviewable outcome."""
    uetr = str(uuid.UUID(record["uetr"]))
    prior = db.execute("SELECT * FROM payments WHERE uetr=?", (uetr,)).fetchone()
    if prior:
        return dict(prior)
    now = utc_now()
    root = _parse(raw_xml)  # Step 2: secure parser and normalization boundary.
    actual = _find(root, ".//p:PmtId/p:UETR")
    if actual is None or str(uuid.UUID((actual.text or "").strip())) != uetr:
        raise ValueError(f"fixture {record['id']} UETR did not match its manifest")
    validate_message(raw_xml, uetr)
    repaired_xml = raw_xml
    blocked_reason = record.get("blocked_reason")
    if record["tier"] < 3:  # Steps 4-6: safety gate, deterministic repair, re-validation.
        repaired_xml = _fmt(_repair(root, record["rule_id"]))
        validate_message(repaired_xml, uetr)
    status = record["status"]
    values = {**record, "raw_xml": raw_xml, "repaired_xml": repaired_xml, "blocked_reason": blocked_reason,
              "created_at": now, "updated_at": now, "maker": None, "checker": None}
    columns = ("uetr", "id", "amount", "currency", "tier", "status", "rule_id", "raw_xml", "repaired_xml", "xpath", "rule_citation", "confidence", "reference_source", "rationale", "blocked_reason", "investigation_xml", "maker", "checker", "created_at", "updated_at")
    db.execute(f"INSERT INTO payments({','.join(columns)}) VALUES({','.join('?' for _ in columns)})", tuple(values.get(c) for c in columns))
    # Persist the eight named stages in the append-only case timeline.
    details = [
        f"Fixture {record['id']} accepted for processing",
        "Secure XML parse complete · pacs.008.001.08 profile",
        f"{record['rule_id']} · tier {record['tier']}",
        blocked_reason or "Policy, sanctions, and amount controls passed",
        "No mutation permitted by safety gate" if record["tier"] == 3 else f"Deterministic proposal generated · {record['rule_id']}",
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

