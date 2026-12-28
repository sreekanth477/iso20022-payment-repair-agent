from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
DB_PATH = Path(os.getenv("PAYMENT_REPAIR_DB", str(DATA_DIR / "workbench.sqlite3")))


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=10, isolation_level="IMMEDIATE")
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA busy_timeout=10000")
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def init_db() -> None:
    with connect() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript("""
        CREATE TABLE IF NOT EXISTS payments (
          uetr TEXT PRIMARY KEY, id TEXT NOT NULL UNIQUE, amount REAL NOT NULL,
          currency TEXT NOT NULL, tier INTEGER NOT NULL CHECK(tier BETWEEN 1 AND 3),
          status TEXT NOT NULL, rule_id TEXT NOT NULL, raw_xml TEXT NOT NULL,
          repaired_xml TEXT NOT NULL, formatted_raw_xml TEXT NOT NULL DEFAULT '',
          formatted_repaired_xml TEXT NOT NULL DEFAULT '', msg_type TEXT NOT NULL DEFAULT 'pacs.008.001.08',
          payment_state TEXT NOT NULL DEFAULT 'REJECTED_PRE_SETTLEMENT',
          schema_profile TEXT NOT NULL DEFAULT 'SWIFT CBPR+ · pacs.008.001.08',
          payment_rail TEXT NOT NULL DEFAULT 'SWIFT CBPR+', xpath TEXT NOT NULL, rule_citation TEXT NOT NULL,
          confidence REAL NOT NULL CHECK(confidence BETWEEN 0 AND 1), reference_source TEXT NOT NULL,
          rationale TEXT NOT NULL, blocked_reason TEXT, investigation_xml TEXT,
          maker TEXT, checker TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS audit_events (
          sequence INTEGER PRIMARY KEY AUTOINCREMENT, uetr TEXT NOT NULL,
          occurred_at TEXT NOT NULL, event TEXT NOT NULL, detail TEXT NOT NULL,
          tone TEXT NOT NULL DEFAULT '', actor TEXT,
          FOREIGN KEY(uetr) REFERENCES payments(uetr)
        );
        CREATE INDEX IF NOT EXISTS audit_uetr_sequence ON audit_events(uetr, sequence);
        CREATE TABLE IF NOT EXISTS controls (
          singleton INTEGER PRIMARY KEY CHECK(singleton=1), kill_switch INTEGER NOT NULL,
          shadow_mode INTEGER NOT NULL, updated_at TEXT NOT NULL
        );
        INSERT OR IGNORE INTO controls(singleton, kill_switch, shadow_mode, updated_at)
          VALUES(1, 0, 0, CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS writebacks (
          idempotency_key TEXT PRIMARY KEY, uetr TEXT NOT NULL, artifact_json TEXT NOT NULL,
          created_at TEXT NOT NULL, FOREIGN KEY(uetr) REFERENCES payments(uetr)
        );
        """)
        existing = {row["name"] for row in db.execute("PRAGMA table_info(payments)")}
        additions = {
            "formatted_raw_xml": "TEXT NOT NULL DEFAULT ''",
            "formatted_repaired_xml": "TEXT NOT NULL DEFAULT ''",
            "msg_type": "TEXT NOT NULL DEFAULT 'pacs.008.001.08'",
            "payment_state": "TEXT NOT NULL DEFAULT 'REJECTED_PRE_SETTLEMENT'",
            "schema_profile": "TEXT NOT NULL DEFAULT 'SWIFT CBPR+ · pacs.008.001.08'",
            "payment_rail": "TEXT NOT NULL DEFAULT 'SWIFT CBPR+'",
        }
        for name, definition in additions.items():
            if name not in existing:
                db.execute(f"ALTER TABLE payments ADD COLUMN {name} {definition}")


def get_controls(db: sqlite3.Connection) -> dict[str, Any]:
    row = db.execute("SELECT kill_switch, shadow_mode, updated_at FROM controls WHERE singleton=1").fetchone()
    return {"global_auto_repair_kill_switch": bool(row["kill_switch"]), "shadow_mode": bool(row["shadow_mode"]), "updated_at": row["updated_at"]}


def list_payments(db: sqlite3.Connection) -> list[dict[str, Any]]:
    return [dict(row) for row in db.execute("SELECT * FROM payments ORDER BY id")]


def get_payment(db: sqlite3.Connection, uetr: str) -> dict[str, Any] | None:
    row = db.execute("SELECT * FROM payments WHERE uetr=?", (uetr,)).fetchone()
    return dict(row) if row else None


def append_event(db: sqlite3.Connection, uetr: str, event: str, detail: str, tone: str = "", actor: str | None = None) -> dict[str, str]:
    now = utc_now()
    db.execute("INSERT INTO audit_events(uetr, occurred_at, event, detail, tone, actor) VALUES(?,?,?,?,?,?)", (uetr, now, event, detail, tone, actor))
    return {"time": datetime.fromisoformat(now).strftime("%H:%M:%S.%f")[:-3], "title": event, "detail": detail, "tone": tone, **({"actor": actor} if actor else {})}

