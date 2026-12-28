from __future__ import annotations

import json
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware

from app.db import store
from app.engine.pipeline import ingest_payment, migrate_display_xml, seed_demo
from app.models.schemas import AuditResponse, Controls, ControlsUpdate, DecisionRequest, DecisionResponse, ExceptionRecord, IngestRequest, ResetResponse


@asynccontextmanager
async def lifespan(_: FastAPI):
    store.init_db()
    with store.connect() as db:
        if db.execute("SELECT COUNT(*) FROM payments").fetchone()[0] == 0:
            seed_demo(db)
        migrate_display_xml(db)
    yield


app = FastAPI(title="ISO 20022 Agentic Payment Repair API", version="1.0.0", lifespan=lifespan)
cors_origins = [origin.strip() for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",") if origin.strip()]
app.add_middleware(CORSMiddleware, allow_origins=cors_origins, allow_credentials=False, allow_methods=["GET", "POST", "PUT", "OPTIONS"], allow_headers=["Content-Type", "Authorization"])


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/exceptions", response_model=list[ExceptionRecord])
def exceptions() -> list[dict[str, Any]]:
    with store.connect() as db:
        return store.list_payments(db)


@app.post("/api/exceptions/ingest", response_model=ExceptionRecord, status_code=201)
def ingest(payload: IngestRequest) -> dict[str, Any]:
    try:
        with store.connect() as db:
            return ingest_payment(db, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/controls", response_model=Controls)
def read_controls() -> dict[str, Any]:
    with store.connect() as db:
        return store.get_controls(db)


@app.put("/api/controls", response_model=Controls)
def update_controls(payload: ControlsUpdate) -> dict[str, Any]:
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(422, "At least one control must be provided")
    with store.connect() as db:
        current = store.get_controls(db)
        kill = changes.get("global_auto_repair_kill_switch", current["global_auto_repair_kill_switch"])
        shadow = changes.get("shadow_mode", current["shadow_mode"])
        now = store.utc_now()
        db.execute("UPDATE controls SET kill_switch=?,shadow_mode=?,updated_at=? WHERE singleton=1", (int(kill), int(shadow), now))
        return store.get_controls(db)


@app.post("/api/demo/reset", response_model=ResetResponse)
def reset_demo() -> dict[str, Any]:
    with store.connect() as db:
        db.execute("DELETE FROM writebacks")
        db.execute("DELETE FROM audit_events")
        db.execute("DELETE FROM payments")
        db.execute("UPDATE controls SET kill_switch=0,shadow_mode=0,updated_at=? WHERE singleton=1", (store.utc_now(),))
        count = seed_demo(db)
        return {"status": "reset", "exceptions": count, "controls": store.get_controls(db)}


def decide(uetr: str, payload: DecisionRequest, *, reject: bool) -> dict[str, Any]:
    try:
        with store.connect() as db:
            payment = store.get_payment(db, uetr)
            if payment is None:
                raise HTTPException(404, "Payment UETR not found")
            controls = store.get_controls(db)
            if controls["global_auto_repair_kill_switch"]:
                raise HTTPException(423, "Global auto-repair kill switch is active")
            if controls["shadow_mode"]:
                raise HTTPException(423, "Shadow mode is active; decisions cannot be committed")
            if payment["tier"] != 2:
                raise HTTPException(409, "Maker-checker decisions are only available for tier 2 payments")
            if payload.maker_id.casefold() == payload.checker_id.casefold():
                raise HTTPException(422, "Maker and checker must be different operators")
            if payment["status"] in {"Released · maker-checker complete", "Rejected by checker"}:
                raise HTTPException(409, f"Payment already has a final decision: {payment['status']}")
            status = "Rejected by checker" if reject else "Released · maker-checker complete"
            db.execute("UPDATE payments SET status=?,maker=?,checker=?,updated_at=? WHERE uetr=?", (status, payload.maker_id, payload.checker_id, store.utc_now(), uetr))
            verb = "Maker-checker rejected" if reject else "Maker-checker approved"
            detail = f"Maker {payload.maker_id}; independent checker {payload.checker_id}"
            event = store.append_event(db, uetr, verb, detail, "amber" if reject else "", payload.checker_id)
            if not reject:
                artifact = {"idempotency_key": f"iso20022:{payment['id']}:{uetr}", "case_id": payment["id"], "message_type": payment["msg_type"], "xml": payment["repaired_xml"]}
                db.execute("INSERT OR IGNORE INTO writebacks(idempotency_key,uetr,artifact_json,created_at) VALUES(?,?,?,?)", (artifact["idempotency_key"], uetr, json.dumps(artifact, ensure_ascii=False), store.utc_now()))
            return {"uetr": uetr, "status": status, "maker_id": payload.maker_id, "checker_id": payload.checker_id, "audit_event": event}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/exceptions/{uetr}/approve", response_model=DecisionResponse)
def approve(uetr: str, payload: DecisionRequest) -> dict[str, Any]:
    return decide(uetr, payload, reject=False)


@app.post("/api/exceptions/{uetr}/reject", response_model=DecisionResponse)
def reject(uetr: str, payload: DecisionRequest) -> dict[str, Any]:
    return decide(uetr, payload, reject=True)


@app.get("/api/audit/{uetr}", response_model=AuditResponse)
def audit(uetr: str) -> dict[str, Any]:
    with store.connect() as db:
        payment = store.get_payment(db, uetr)
        if payment is None:
            raise HTTPException(404, "Payment UETR not found")
        rows = db.execute("SELECT occurred_at,event,detail,tone,actor FROM audit_events WHERE uetr=? ORDER BY sequence", (uetr,)).fetchall()
        events = [{"time": datetime.fromisoformat(r["occurred_at"]).strftime("%H:%M:%S.%f")[:-3], "title": r["event"], "detail": r["detail"], "tone": r["tone"], "timestamp": r["occurred_at"], **({"actor": r["actor"]} if r["actor"] else {})} for r in rows]
        if payment["status"] == "Released · maker-checker complete":
            decision = "approved"
        elif payment["status"] == "Rejected by checker":
            decision = "rejected"
        elif payment["tier"] == 3:
            decision = "blocked"
        else:
            decision = "pending"
        return {"case_id": payment["id"], "uetr": uetr, "generated_at": datetime.now(timezone.utc), "rule_id": payment["rule_id"], "confidence": payment["confidence"], "decision": decision, "events": events, "record_integrity": "append-only"}


@app.get("/")
def root() -> dict[str, str]:
    return {"service": "ISO 20022 Agentic Payment Repair API", "docs": "/docs"}

