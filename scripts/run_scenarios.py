"""Run the documented conversational scenarios on a fresh demo database and save transcripts.

Usage:  python scripts/run_scenarios.py
Output: evidence/transcripts/*.md  and  evidence/scenario_results.json
Each scenario starts from a freshly seeded database (reference date fixed to 2026-12-10).
"""

import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("CRAFTTRACK_TODAY", "2026-12-10")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from crafttrack import db, seed  # noqa: E402
from crafttrack.dialogue import DialogueManager  # noqa: E402
from crafttrack.nlu import NLU  # noqa: E402

SCENARIOS = [
    {"id": "UC1", "title": "Check order status and what is blocking it",
     "turns": ["hi", "what is the status of ORD-1002", "mark warping done for it"],
     "expect": "Status shows 2/5 stages, missing colour-fastness QC; warping attempt FAILED with rule R2 reason."},
    {"id": "UC2", "title": "Record a quality check and advance production (multi-turn context)",
     "turns": ["status of ORD-1002", "colour fastness test passed", "mark the next stage done", "what's left on that order"],
     "expect": "QC recorded SUCCESS, Warping marked SUCCESS, ORD-1002 reused in all turns without being repeated."},
    {"id": "UC3", "title": "Create a new order through slot filling and confirmation",
     "turns": ["I want to create an order", "dhokra", "8", "15 jan", "yes"],
     "expect": "Asks craft, quantity, due date one at a time; confirms; creates ORD-1006 SUCCESS; ORD-1006 becomes active."},
    {"id": "UC4", "title": "Log material usage with compatibility and stock checks",
     "turns": ["status of ORD-1002", "log material for this order", "zari thread", "4", "used 3 spools of zari thread", "how much zari thread is left"],
     "expect": "Asks material then amount; 4 spools logged (SUCCESS) with low-stock warning; 3 more rejected (insufficient stock)."},
    {"id": "UC5", "title": "Flag incomplete orders, then dispatch with supervisor approval",
     "turns": ["which orders have missing steps", "dispatch ORD-1004", "dispatch ORD-1003", "yes"],
     "expect": "ORD-1004 listed first (QC failed); its dispatch FAILED; ORD-1003 PENDING APPROVAL then SIMULATED dispatch."},
    {"id": "N1", "title": "Negative: unknown order id, then recovery",
     "turns": ["mark weaving done for ORD-1099", "ORD-1001", "mark painting done for ORD-1001"],
     "expect": "Reports order not found and lists real ids; no crash; continues normally."},
    {"id": "N2", "title": "Negative: courier tool unavailable during dispatch", "env": {"CRAFTTRACK_SIMULATE_OUTAGE": "courier"},
     "turns": ["dispatch ORD-1003", "yes", "status of ORD-1003"],
     "expect": "Approval step returns FAILED 'NOT completed'; order rolled back to ready_for_dispatch; no false success."},
    {"id": "N3", "title": "Edge: ambiguous request with no context, then clarification",
     "turns": ["mark it done", "ORD-1005", "yes"],
     "expect": "Asks which order; proposes next pending stage; marks it only after yes."},
    {"id": "N4", "title": "Edge: wrong material for craft, out-of-scope and gibberish input",
     "turns": ["used 10 kg brass scrap on ORD-1002", "what's the weather in bengaluru", "qwzx plok trrr", ""],
     "expect": "Material rejected with allowed list; out-of-scope politely declined; gibberish -> clarification; empty input handled."},
    {"id": "N5", "title": "Negative: past due date and invalid stage name",
     "turns": ["new order for 2 silk sarees due 2026-11-01", "in 2 weeks", "yes", "mark glazing done for ORD-1002"],
     "expect": "Past date rejected and re-asked (craft and quantity kept); order created; invalid stage explained with valid list."},
]


def run():
    out_dir = ROOT / "evidence" / "transcripts"
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_db = ROOT / "evidence" / "_scenario.db"
    conn = db.connect(tmp_db)
    seed.seed(conn)
    nlu = NLU(conn)
    results = []
    for sc in SCENARIOS:
        for k, v in sc.get("env", {}).items():
            os.environ[k] = v
        seed.seed(conn)
        nlu.extractor.refresh()
        dm = DialogueManager(conn, session_id=sc["id"], nlu=nlu)
        lines = [f"# {sc['id']} - {sc['title']}", "", f"**Expected:** {sc['expect']}", ""]
        turns = []
        for t in sc["turns"]:
            t0 = time.perf_counter()
            r = dm.handle(t)
            ms = (time.perf_counter() - t0) * 1000
            turns.append({"user": t, "bot": r.text, "intent": r.intent, "confidence": round(r.confidence, 3),
                          "statuses": r.statuses, "context_used": r.context_used, "latency_ms": round(ms, 1)})
            lines += [f"**User:** {t if t else '(empty input)'}", "",
                      f"_intent: {r.intent} ({r.confidence:.2f}){' | context reused' if r.context_used else ''}"
                      f"{' | status: ' + ', '.join(r.statuses) if r.statuses else ''}_", "",
                      "```", r.text, "```", ""]
        for k in sc.get("env", {}):
            os.environ.pop(k, None)
        (out_dir / f"{sc['id']}.md").write_text("\n".join(lines), encoding="utf-8")
        results.append({"id": sc["id"], "title": sc["title"], "expect": sc["expect"], "turns": turns})
        print(f"{sc['id']}: {len(turns)} turns written")
    (ROOT / "evidence" / "scenario_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    conn.close()
    tmp_db.unlink(missing_ok=True)


if __name__ == "__main__":
    run()
