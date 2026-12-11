"""Production and quality rules engine (Member 3).

Pure, read-only checks. Each check returns a RuleResult; nothing here writes to the
database. Keeping validation separate from execution (tools.py) means the dialogue
manager can explain *why* an action is blocked before anything is attempted.

Rules enforced
--------------
R1  Stages must be completed in sequence.
R2  A stage cannot start while the previous stage's quality checkpoint is missing or failed.
R3  A QC result can only be recorded for a stage that is done and has a checkpoint.
R4  Material must be approved for the order's craft and stock must cover the quantity.
R5  Dispatch requires every stage done and every checkpoint's latest result = pass.
R6  Dispatched / pending-approval orders are frozen for production changes.
R7  New orders: known craft, quantity 1-500, due date not in the past.
R8  No material may be logged while an order is in rework after a failed QC.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Optional

from . import config, db

FROZEN_STATUSES = {"pending_dispatch_approval", "dispatched_simulated"}
MAX_ORDER_QTY = 500


@dataclass
class RuleResult:
    ok: bool
    reasons: list[str] = field(default_factory=list)
    data: dict = field(default_factory=dict)


# ------------------------------------------------------------------ progress model
def order_progress(conn, order_id: str) -> Optional[dict]:
    """Build a full picture of an order: stages, QC gates, next step and missing items."""
    order = db.get_order(conn, order_id)
    if order is None:
        return None
    templates = {t["seq"]: t for t in db.stage_templates(conn, order["craft_code"])}
    stages = []
    missing = []
    next_stage = None
    for s in db.order_stages(conn, order_id):
        checkpoint = templates[s["seq"]]["qc_checkpoint"]
        qc = db.latest_qc(conn, order_id, s["seq"]) if checkpoint else None
        qc_state = None
        if checkpoint:
            qc_state = qc["result"] if qc else "missing"
        stages.append(
            {
                "seq": s["seq"],
                "stage": s["stage_name"],
                "status": s["status"],
                "checkpoint": checkpoint,
                "qc": qc_state,
                "qc_notes": qc["notes"] if qc else None,
            }
        )
        if s["status"] != "done":
            missing.append(f"Stage {s['seq']} '{s['stage_name']}' not done")
            if next_stage is None:
                next_stage = {"seq": s["seq"], "stage": s["stage_name"]}
        if checkpoint and s["status"] == "done" and qc_state != "pass":
            label = "FAILED" if qc_state == "fail" else "not recorded"
            missing.append(f"QC '{checkpoint}' after {s['stage_name']} {label}")

    days_left = (date.fromisoformat(order["due_date"]) - config.today()).days
    done = sum(1 for s in stages if s["status"] == "done")
    return {
        "order_id": order_id,
        "craft_code": order["craft_code"],
        "craft_name": db.get_craft(conn, order["craft_code"])["name"],
        "customer_ref": order["customer_ref"],
        "quantity": order["quantity"],
        "due_date": order["due_date"],
        "days_left": days_left,
        "status": order["status"],
        "stages": stages,
        "done_count": done,
        "total_stages": len(stages),
        "next_stage": next_stage,
        "missing": missing,
        "materials": [dict(r) for r in db.material_usage_for_order(conn, order_id)],
    }


def derive_status(conn, order_id: str) -> str:
    """Status implied by the production record (ignores dispatch states)."""
    p = order_progress(conn, order_id)
    if p["status"] in FROZEN_STATUSES:
        return p["status"]
    if any(s["qc"] == "fail" for s in p["stages"]):
        return "rework_required"
    if not p["missing"]:
        return "ready_for_dispatch"
    return "in_production"


# ------------------------------------------------------------------ checks
def _frozen(p: dict) -> Optional[str]:
    if p["status"] in FROZEN_STATUSES:
        return f"{p['order_id']} is '{p['status']}' and cannot be changed (R6)."
    return None


def check_complete_stage(conn, order_id: str, seq: int) -> RuleResult:
    p = order_progress(conn, order_id)
    if p is None:
        return RuleResult(False, [f"Order {order_id} does not exist."])
    if (msg := _frozen(p)):
        return RuleResult(False, [msg])
    stage = next((s for s in p["stages"] if s["seq"] == seq), None)
    if stage is None:
        return RuleResult(False, [f"{p['craft_name']} has no stage {seq}."])
    if stage["status"] == "done":
        return RuleResult(False, [f"Stage '{stage['stage']}' is already done for {order_id}."])
    reasons = []
    for prev in p["stages"]:
        if prev["seq"] >= seq:
            break
        if prev["status"] != "done":
            reasons.append(f"Earlier stage '{prev['stage']}' is not done yet (R1).")
        elif prev["checkpoint"] and prev["qc"] != "pass":
            state = "failed" if prev["qc"] == "fail" else "not been recorded"
            reasons.append(
                f"Quality checkpoint '{prev['checkpoint']}' after '{prev['stage']}' has {state} (R2)."
            )
    return RuleResult(not reasons, reasons, {"stage": stage, "progress": p})


def check_qc(conn, order_id: str, seq: int) -> RuleResult:
    p = order_progress(conn, order_id)
    if p is None:
        return RuleResult(False, [f"Order {order_id} does not exist."])
    if (msg := _frozen(p)):
        return RuleResult(False, [msg])
    stage = next((s for s in p["stages"] if s["seq"] == seq), None)
    if stage is None:
        return RuleResult(False, [f"{p['craft_name']} has no stage {seq}."])
    if not stage["checkpoint"]:
        gated = [s["stage"] for s in p["stages"] if s["checkpoint"]]
        return RuleResult(
            False,
            [f"'{stage['stage']}' has no quality checkpoint. Checkpoints exist after: {', '.join(gated)} (R3)."],
        )
    if stage["status"] != "done":
        return RuleResult(
            False, [f"'{stage['stage']}' is not done yet, so its QC cannot be recorded (R3)."]
        )
    return RuleResult(True, data={"stage": stage, "progress": p})


def check_material(conn, order_id: str, material: str, qty: float) -> RuleResult:
    p = order_progress(conn, order_id)
    if p is None:
        return RuleResult(False, [f"Order {order_id} does not exist."])
    if (msg := _frozen(p)):
        return RuleResult(False, [msg])
    if p["status"] == "rework_required":
        return RuleResult(False, [f"{order_id} is in 'rework_required' after a failed QC; record a passing re-inspection before logging more material (R8)."])
    mat = db.get_material(conn, material)
    if mat is None:
        return RuleResult(False, [f"Unknown material '{material}'."])
    if qty is None or qty <= 0:
        return RuleResult(False, ["Quantity must be greater than zero."])
    if not db.craft_allows_material(conn, p["craft_code"], material):
        allowed = ", ".join(db.materials_for_craft(conn, p["craft_code"]))
        return RuleResult(
            False, [f"'{material}' is not an approved material for {p['craft_name']} (allowed: {allowed}) (R4)."]
        )
    if mat["stock"] < qty:
        return RuleResult(
            False,
            [f"Insufficient stock: {mat['stock']:g} {mat['unit']} of {material} available, {qty:g} requested (R4)."],
            {"material": dict(mat)},
        )
    return RuleResult(True, data={"material": dict(mat), "progress": p})


def check_dispatch(conn, order_id: str) -> RuleResult:
    p = order_progress(conn, order_id)
    if p is None:
        return RuleResult(False, [f"Order {order_id} does not exist."])
    if p["status"] == "dispatched_simulated":
        return RuleResult(False, [f"{order_id} has already been dispatched (simulated)."])
    if p["status"] == "pending_dispatch_approval":
        return RuleResult(False, [f"{order_id} is already awaiting dispatch approval."])
    if p["missing"]:
        return RuleResult(False, [m + " (R5)." for m in p["missing"]], {"progress": p})
    return RuleResult(True, data={"progress": p})


def validate_new_order(conn, craft_code: str, quantity: int, due: date) -> RuleResult:
    reasons = []
    if db.get_craft(conn, craft_code) is None:
        reasons.append(f"Unknown craft type '{craft_code}'.")
    if quantity is None or quantity < 1 or quantity > MAX_ORDER_QTY:
        reasons.append(f"Quantity must be between 1 and {MAX_ORDER_QTY}.")
    if due is None or due < config.today():
        reasons.append("Due date cannot be in the past (R7).")
    return RuleResult(not reasons, reasons)


def find_incomplete_orders(conn, at_risk_days: int = None) -> list[dict]:
    """Orders with missing stages/QC. Sorted: failed QC first, then by due date."""
    at_risk_days = config.AT_RISK_DAYS if at_risk_days is None else at_risk_days
    flagged = []
    for o in db.list_orders(conn):
        if o["status"] == "dispatched_simulated":
            continue
        p = order_progress(conn, o["order_id"])
        if not p["missing"]:
            continue
        has_fail = any(s["qc"] == "fail" for s in p["stages"])
        flagged.append(
            {
                "order_id": p["order_id"],
                "craft_name": p["craft_name"],
                "due_date": p["due_date"],
                "days_left": p["days_left"],
                "at_risk": p["days_left"] <= at_risk_days,
                "qc_failed": has_fail,
                "missing": p["missing"],
            }
        )
    flagged.sort(key=lambda f: (not f["qc_failed"], f["days_left"]))
    return flagged
