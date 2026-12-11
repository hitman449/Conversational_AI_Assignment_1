"""Data-access layer (Member 2).

Thin repository over SQLite. All SQL lives here so the rules engine and dialogue
manager never write SQL directly. Every function takes an open connection so tests
can use an in-memory or temp database.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS craft_types (
    code        TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    aliases     TEXT NOT NULL DEFAULT ''      -- comma-separated synonyms for NLU
);

CREATE TABLE IF NOT EXISTS stage_templates (
    craft_code    TEXT NOT NULL REFERENCES craft_types(code),
    seq           INTEGER NOT NULL,
    stage_name    TEXT NOT NULL,
    qc_checkpoint TEXT,                       -- NULL = no quality gate after this stage
    PRIMARY KEY (craft_code, seq)
);

CREATE TABLE IF NOT EXISTS materials (
    name          TEXT PRIMARY KEY,
    unit          TEXT NOT NULL,
    stock         REAL NOT NULL CHECK (stock >= 0),
    reorder_level REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS craft_materials (
    craft_code TEXT NOT NULL REFERENCES craft_types(code),
    material   TEXT NOT NULL REFERENCES materials(name),
    PRIMARY KEY (craft_code, material)
);

CREATE TABLE IF NOT EXISTS orders (
    order_id     TEXT PRIMARY KEY,
    customer_ref TEXT NOT NULL,
    craft_code   TEXT NOT NULL REFERENCES craft_types(code),
    quantity     INTEGER NOT NULL CHECK (quantity > 0),
    due_date     TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'in_production',
    created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS order_stages (
    order_id     TEXT NOT NULL REFERENCES orders(order_id),
    seq          INTEGER NOT NULL,
    stage_name   TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending',   -- pending | done
    completed_at TEXT,
    PRIMARY KEY (order_id, seq)
);

CREATE TABLE IF NOT EXISTS quality_checks (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id   TEXT NOT NULL REFERENCES orders(order_id),
    seq        INTEGER NOT NULL,
    checkpoint TEXT NOT NULL,
    result     TEXT NOT NULL CHECK (result IN ('pass', 'fail')),
    notes      TEXT,
    checked_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS material_usage (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id  TEXT NOT NULL REFERENCES orders(order_id),
    material  TEXT NOT NULL REFERENCES materials(name),
    qty       REAL NOT NULL CHECK (qty > 0),
    logged_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS action_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ts         TEXT NOT NULL,
    session_id TEXT,
    action     TEXT NOT NULL,
    params     TEXT,
    status     TEXT NOT NULL,     -- SUCCESS | SIMULATED | FAILED | PENDING_APPROVAL
    message    TEXT
);

CREATE TABLE IF NOT EXISTS dialogue_sessions (
    session_id TEXT PRIMARY KEY,
    state_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def connect(path: str | Path = ":memory:") -> sqlite3.Connection:
    """Open a SQLite connection for the data-access functions.

    File-backed databases get a parent directory if needed. Rows support both
    numeric and column-name access, and foreign-key constraints are enabled.
    """
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


# ---------------------------------------------------------------- reference data
def list_crafts(conn) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM craft_types ORDER BY code").fetchall()


def get_craft(conn, code: str) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM craft_types WHERE code = ?", (code,)).fetchone()


def stage_templates(conn, craft_code: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM stage_templates WHERE craft_code = ? ORDER BY seq", (craft_code,)
    ).fetchall()


def all_stage_names(conn) -> list[str]:
    return [r[0] for r in conn.execute("SELECT DISTINCT stage_name FROM stage_templates")]


def list_materials(conn) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM materials ORDER BY name").fetchall()


def get_material(conn, name: str) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM materials WHERE name = ?", (name,)).fetchone()


def craft_allows_material(conn, craft_code: str, material: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM craft_materials WHERE craft_code = ? AND material = ?",
        (craft_code, material),
    ).fetchone()
    return row is not None


def materials_for_craft(conn, craft_code: str) -> list[str]:
    return [
        r[0]
        for r in conn.execute(
            "SELECT material FROM craft_materials WHERE craft_code = ? ORDER BY material",
            (craft_code,),
        )
    ]


# ---------------------------------------------------------------- orders
def next_order_id(conn) -> str:
    row = conn.execute(
        "SELECT MAX(CAST(SUBSTR(order_id, 5) AS INTEGER)) FROM orders"
    ).fetchone()
    n = (row[0] or 1000) + 1
    return f"ORD-{n}"


def insert_order(conn, customer_ref: str, craft_code: str, quantity: int, due_date: str) -> str:
    """Create an order and copy the craft's stage template into order_stages (one transaction)."""
    order_id = next_order_id(conn)
    with conn:
        conn.execute(
            "INSERT INTO orders (order_id, customer_ref, craft_code, quantity, due_date, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, 'in_production', ?)",
            (order_id, customer_ref, craft_code, quantity, due_date, _now()),
        )
        for t in stage_templates(conn, craft_code):
            conn.execute(
                "INSERT INTO order_stages (order_id, seq, stage_name) VALUES (?, ?, ?)",
                (order_id, t["seq"], t["stage_name"]),
            )
    return order_id


def get_order(conn, order_id: str) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()


def list_orders(conn, status: Optional[str] = None) -> list[sqlite3.Row]:
    if status:
        return conn.execute(
            "SELECT * FROM orders WHERE status = ? ORDER BY due_date", (status,)
        ).fetchall()
    return conn.execute("SELECT * FROM orders ORDER BY due_date").fetchall()


def set_order_status(conn, order_id: str, status: str) -> None:
    with conn:
        conn.execute("UPDATE orders SET status = ? WHERE order_id = ?", (status, order_id))


def order_stages(conn, order_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM order_stages WHERE order_id = ? ORDER BY seq", (order_id,)
    ).fetchall()


def mark_stage_done(conn, order_id: str, seq: int) -> None:
    with conn:
        conn.execute(
            "UPDATE order_stages SET status = 'done', completed_at = ? WHERE order_id = ? AND seq = ?",
            (_now(), order_id, seq),
        )


def material_usage_for_order(conn, order_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT material, SUM(qty) AS total FROM material_usage WHERE order_id = ? "
        "GROUP BY material ORDER BY material",
        (order_id,),
    ).fetchall()


def order_history(conn, order_id: str) -> list[dict]:
    """Return an order's production events as a timestamp-ordered timeline.

    Each result has ``ts``, ``kind`` (``stage``, ``qc`` or ``material``), and
    ``detail`` fields. Events are collected from the stage, quality-check, and
    material-usage records; an order with no recorded events returns an empty list.
    """
    rows = conn.execute(
        """
        SELECT completed_at AS ts, 'stage' AS kind, stage_name AS detail
          FROM order_stages WHERE order_id = ? AND status = 'done'
        UNION ALL
        SELECT checked_at, 'qc', checkpoint || ': ' || result || COALESCE(' (' || NULLIF(notes, '') || ')', '')
          FROM quality_checks WHERE order_id = ?
        UNION ALL
        SELECT logged_at, 'material', material || ' x ' || qty
          FROM material_usage WHERE order_id = ?
        ORDER BY ts
        """,
        (order_id, order_id, order_id),
    ).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------- quality checks
def insert_qc(conn, order_id: str, seq: int, checkpoint: str, result: str, notes: str = "") -> int:
    with conn:
        cur = conn.execute(
            "INSERT INTO quality_checks (order_id, seq, checkpoint, result, notes, checked_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (order_id, seq, checkpoint, result, notes, _now()),
        )
    return cur.lastrowid


def latest_qc(conn, order_id: str, seq: int) -> Optional[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM quality_checks WHERE order_id = ? AND seq = ? ORDER BY id DESC LIMIT 1",
        (order_id, seq),
    ).fetchone()


# ---------------------------------------------------------------- material usage
def record_material_usage(conn, order_id: str, material: str, qty: float) -> None:
    """Deduct stock and log usage atomically; the CHECK(stock>=0) guards against overdraw."""
    with conn:
        conn.execute("UPDATE materials SET stock = stock - ? WHERE name = ?", (qty, material))
        conn.execute(
            "INSERT INTO material_usage (order_id, material, qty, logged_at) VALUES (?, ?, ?, ?)",
            (order_id, material, qty, _now()),
        )


# ---------------------------------------------------------------- audit + sessions
def log_action(conn, session_id: str, action: str, params: dict, status: str, message: str) -> None:
    with conn:
        conn.execute(
            "INSERT INTO action_log (ts, session_id, action, params, status, message) VALUES (?, ?, ?, ?, ?, ?)",
            (_now(), session_id, action, json.dumps(params, default=str), status, message),
        )


def recent_actions(conn, limit: int = 20) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM action_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()


def save_session(conn, session_id: str, state: dict[str, Any]) -> None:
    with conn:
        conn.execute(
            "INSERT INTO dialogue_sessions (session_id, state_json, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(session_id) DO UPDATE SET state_json = excluded.state_json, updated_at = excluded.updated_at",
            (session_id, json.dumps(state, default=str), _now()),
        )


def load_session(conn, session_id: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT state_json FROM dialogue_sessions WHERE session_id = ?", (session_id,)
    ).fetchone()
    return json.loads(row[0]) if row else None
