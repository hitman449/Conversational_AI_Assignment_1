"""Response generation (Member 4).

Template-based natural-language generation. Every tool outcome is prefixed with its
explicit execution status tag so the user can always tell a real change from a simulated
one, a failure, or something still awaiting approval.
"""

from __future__ import annotations

from .tools import ActionResult, ActionStatus

STATUS_TAG = {
    ActionStatus.SUCCESS: "[SUCCESS]",
    ActionStatus.SIMULATED: "[SIMULATED]",
    ActionStatus.FAILED: "[FAILED]",
    ActionStatus.PENDING_APPROVAL: "[PENDING APPROVAL]",
}

HELP_TEXT = (
    "I track craft orders through their production stages and quality checkpoints. You can ask me to:\n"
    "- show an order's status: \"status of ORD-1002\"\n"
    "- list orders, or \"which orders have missing steps\"\n"
    "- create an order: \"new order for 3 blue pottery vases due 20 Dec\"\n"
    "- complete a stage: \"mark dyeing done for ORD-1002\"\n"
    "- record a quality check: \"colour fastness test passed\" / \"final inspection failed because ...\"\n"
    "- log material usage: \"used 2 kg silk yarn on ORD-1002\", or check stock\n"
    "- dispatch a finished order (needs supervisor approval; courier is simulated in Phase I)\n"
    "Say \"cancel\" at any time to drop the current request."
)


def qty_unit(qty: float, unit: str) -> str:
    """'4 spools', '1 spool', '2.5 kg' - pluralise countable units, never abbreviations like kg/ml/g."""
    countable = {"spool", "sheet", "piece", "litre"}
    if unit in countable and qty != 1:
        unit += "s"
    return f"{qty:g} {unit}"


def render_action(r: ActionResult) -> str:
    lines = [f"{STATUS_TAG[r.status]} {r.message}"]
    for reason in r.reasons:
        lines.append(f"  - {reason}")
    return "\n".join(lines)


def render_progress(p: dict, short: bool = False) -> str:
    days = p["days_left"]
    due_txt = f"{days} days left" if days >= 0 else f"OVERDUE by {-days} days"
    lines = [
        f"{p['order_id']} | {p['craft_name']} x {p['quantity']} | customer {p['customer_ref']}",
        f"Due {p['due_date']} ({due_txt}) | status: {p['status']} | {p['done_count']}/{p['total_stages']} stages done",
    ]
    if short:
        return "\n".join(lines)
    nxt = p["next_stage"]["seq"] if p["next_stage"] else None
    for s in p["stages"]:
        mark = "[x]" if s["status"] == "done" else "[ ]"
        line = f"  {mark} {s['seq']}. {s['stage']}"
        if s["checkpoint"]:
            qc = s["qc"] if s["status"] == "done" else "after stage"
            line += f"  | QC '{s['checkpoint']}': {qc}"
            if s["qc"] == "fail" and s["qc_notes"]:
                line += f" ({s['qc_notes']})"
        if s["seq"] == nxt:
            line += "  <- next"
        lines.append(line)
    if p["materials"]:
        used = ", ".join(f"{m['material']} {m['total']:g}" for m in p["materials"])
        lines.append(f"Materials used: {used}")
    if p["missing"]:
        lines.append("Outstanding: " + "; ".join(p["missing"]))
    else:
        lines.append("All stages and quality checkpoints complete - ready for dispatch.")
    return "\n".join(lines)


def render_flagged(flagged: list[dict]) -> str:
    if not flagged:
        return "No open order has missing stages or quality checks."
    lines = [f"{len(flagged)} order(s) have incomplete production or quality steps:"]
    for f in flagged:
        tags = []
        if f["qc_failed"]:
            tags.append("QC FAILED")
        if f["at_risk"]:
            tags.append(f"DUE IN {f['days_left']}d" if f["days_left"] >= 0 else "OVERDUE")
        tag = f" [{', '.join(tags)}]" if tags else ""
        lines.append(f"- {f['order_id']} ({f['craft_name']}, due {f['due_date']}){tag}")
        for m in f["missing"][:3]:
            lines.append(f"    * {m}")
        if len(f["missing"]) > 3:
            lines.append(f"    * ... and {len(f['missing']) - 3} more")
    return "\n".join(lines)


def render_order_list(orders: list) -> str:
    if not orders:
        return "There are no orders yet."
    lines = ["Orders (by due date):"]
    for o in orders:
        lines.append(f"- {o['order_id']}: {o['craft_code']} x {o['quantity']}, due {o['due_date']}, {o['status']}")
    return "\n".join(lines)


def render_stock(materials: list, only: str = None) -> str:
    rows = [m for m in materials if (only is None or m["name"] == only)]
    lines = []
    for m in rows:
        low = "  <- LOW, reorder" if m["stock"] <= m["reorder_level"] else ""
        lines.append(f"- {m['name']}: {m['stock']:g} {m['unit']} (reorder at {m['reorder_level']:g}){low}")
    head = "Stock level:" if only else "Material stock:"
    return head + "\n" + "\n".join(lines)
