"""Response generation (Member 4).

Template-based natural-language generation. Every tool outcome is prefixed with its
explicit execution status tag so the user can always tell a real change from a simulated
one, a failure, or something still awaiting approval.

Templates below are the only source of bot wording for tool results and lists.
"""

from __future__ import annotations

import re

from .tools import ActionResult, ActionStatus

STATUS_TAG = {
    ActionStatus.SUCCESS: "[SUCCESS]",
    ActionStatus.SIMULATED: "[SIMULATED]",
    ActionStatus.FAILED: "[FAILED]",
    ActionStatus.PENDING_APPROVAL: "[PENDING APPROVAL]",
}

_ANSI = {
    "[SUCCESS]": "\033[32m[SUCCESS]\033[0m",
    "[SIMULATED]": "\033[36m[SIMULATED]\033[0m",
    "[FAILED]": "\033[31m[FAILED]\033[0m",
    "[PENDING APPROVAL]": "\033[33m[PENDING APPROVAL]\033[0m",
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
    "- ask \"what's next\" for a grounded next action on the order in focus\n"
    "- say \"summary\" to recap this session, or \"repeat\" to hear the last reply\n"
    "Say \"cancel\" at any time to drop the current request. CLI slash commands: /state /history /reset"
)


def qty_unit(qty: float, unit: str) -> str:
    """'4 spools', '1 spool', '2.5 kg' - pluralise countable units, never abbreviations like kg/ml/g."""
    countable = {"spool", "sheet", "piece", "litre"}
    if unit in countable and qty != 1:
        unit += "s"
    return f"{qty:g} {unit}"


def colorize_status_tags(text: str) -> str:
    """Wrap explicit execution-status tags in ANSI colours for a terminal."""
    for tag, painted in _ANSI.items():
        text = text.replace(tag, painted)
    return text


def next_actions(progress: dict) -> list[tuple[str, str]]:
    """Grounded (label, utterance) pairs from an order_progress snapshot.

    Priority: open/failed QC gate, then the next pending stage, then dispatch
    when nothing is outstanding. Used by the dialogue manager, Streamlit chips
    and the CLI — not by the rules/tool layer.
    """
    if not progress:
        return []
    oid = progress["order_id"]
    actions: list[tuple[str, str]] = []
    for stage in progress["stages"]:
        if not (stage["checkpoint"] and stage["status"] == "done" and stage["qc"] != "pass"):
            continue
        cp = stage["checkpoint"]
        if stage["qc"] == "fail":
            actions.append((f"Re-record {cp} as pass", f"{cp} passed for {oid}"))
        else:
            actions.append((f"Record {cp} pass", f"{cp} passed for {oid}"))
        break
    if not actions and progress.get("next_stage"):
        stage_name = progress["next_stage"]["stage"]
        actions.append((f"Complete {stage_name}", f"mark {stage_name} done for {oid}"))
    if not progress.get("missing"):
        actions.append((f"Dispatch {oid}", f"dispatch {oid}"))
    return actions[:3]


def render_next_steps(progress: dict) -> str:
    acts = next_actions(progress)
    if not acts:
        return "There is no further production action on this order."
    lines = ["Suggested next:"]
    for label, utterance in acts:
        lines.append(f"  - {label}: \"{utterance}\"")
    return "\n".join(lines)


def render_session_summary(state: dict) -> str:
    """Short recap of focus, open frames and the last few turns."""
    lines = ["Session recap:"]
    lines.append(f"- Turns so far: {state.get('turn', 0)}")
    lines.append(f"- Order in focus: {state.get('active_order') or '(none)'}")
    pending = state.get("pending")
    if pending:
        asked = pending.get("asked") or "a missing slot"
        lines.append(f"- Open task: {pending['intent']} (still need {asked})")
    conf = state.get("awaiting_confirmation")
    if conf:
        lines.append(f"- Waiting for yes/no on: {conf['action']}")
    if not pending and not conf:
        lines.append("- No slot-filling or confirmation is open.")
    history = state.get("history") or []
    if history:
        last = history[-1]
        intent = last.get("intent") or "?"
        user = (last.get("user") or "").strip() or "(empty)"
        lines.append(f"- Last user turn ({intent}): {user}")
    return "\n".join(lines)


def render_history(history: list, limit: int = 8) -> str:
    if not history:
        return "No turns in this session yet."
    lines = [f"Last {min(limit, len(history))} turn(s):"]
    for item in history[-limit:]:
        user = item.get("user") or "(empty)"
        bot = (item.get("bot") or "").replace("\n", " / ")
        if len(bot) > 160:
            bot = bot[:157] + "..."
        lines.append(f"- T{item.get('turn', '?')} you: {user}")
        lines.append(f"    bot ({item.get('intent', '?')}): {bot}")
    return "\n".join(lines)


def render_state_debug(state: dict) -> str:
    """Operator view of the persisted dialogue frame (CLI /state, sidebar)."""
    pending = state.get("pending")
    conf = state.get("awaiting_confirmation")
    lines = [
        f"session={state.get('session_id')}",
        f"turn={state.get('turn', 0)}",
        f"active_order={state.get('active_order') or '-'}",
        f"failed_clarifications={state.get('failed_clarifications', 0)}",
        f"pending={pending['intent'] if pending else '-'}"
        + (f" slots={pending['slots']} asking={pending.get('asked')}" if pending else ""),
        f"awaiting={conf['action'] if conf else '-'}",
    ]
    return "\n".join(lines)


def render_transcript(messages: list[dict]) -> str:
    """Markdown transcript for download from the Streamlit UI."""
    lines = ["# CraftTrack transcript", ""]
    for m in messages:
        role = "User" if m.get("role") == "user" else "Assistant"
        lines.append(f"**{role}:**")
        lines.append("")
        lines.append("```")
        lines.append(m.get("content") or "")
        lines.append("```")
        if m.get("meta"):
            lines.append("")
            lines.append(f"_{m['meta']}_")
        lines.append("")
    return "\n".join(lines) if len(lines) > 2 else "# CraftTrack transcript\n\n_(empty session)_\n"


def render_action(r: ActionResult) -> str:
    """Prefix the tool message with SUCCESS / SIMULATED / FAILED / PENDING APPROVAL."""
    lines = [f"{STATUS_TAG[r.status]} {r.message}"]
    for reason in r.reasons:
        lines.append(f"  - {reason}")
    return "\n".join(lines)


def render_progress(p: dict, short: bool = False) -> str:
    """Full (or short) status block for a single order, including stage checklist."""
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
    extra = render_next_steps(p)
    if extra:
        lines.append(extra)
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
    if only and not rows:
        known = ", ".join(m["name"] for m in materials)
        return f"I don't stock a material called '{only}'. Known materials: {known}."
    if not rows:
        return "No materials are on record yet."
    lines = []
    for m in rows:
        low = "  <- LOW, reorder" if m["stock"] <= m["reorder_level"] else ""
        lines.append(f"- {m['name']}: {m['stock']:g} {m['unit']} (reorder at {m['reorder_level']:g}){low}")
    head = "Stock level:" if only else "Material stock:"
    return head + "\n" + "\n".join(lines)


_ORDER_ID = re.compile(r"\bORD-\d+\b", re.IGNORECASE)


def extract_order_id(text: str):
    """Pull an order id out of free text (used by meta-commands, not NLU)."""
    m = _ORDER_ID.search(text or "")
    return m.group(0).upper() if m else None
