"""Member 4 - dialogue manager: scenario, multi-turn, negative and edge tests.

Scenario tests follow S1-S6; MT* cover context; N* cover recovery and edges.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cli as crafttrack_cli  # noqa: E402
from crafttrack import db, nlg  # noqa: E402
from crafttrack.dialogue import DialogueManager  # noqa: E402
from conftest import say  # noqa: E402


# ---------------------------------------------------------------- scenario tests (S1-S6)
def test_S1_order_status(dm):
    """S1: status of ORD-1002 reports progress and the open QC gate."""
    r = dm.handle("what is the status of ORD-1002")
    assert r.intent == "order_status" and "2/5 stages done" in r.text and "Colour fastness test" in r.text
    assert "Suggested next:" in r.text and r.suggestions


def test_S2_blocked_stage_explains_reason(dm):
    r = dm.handle("mark warping done for ORD-1002")
    assert r.statuses == ["FAILED"] and "Colour fastness test" in r.text


def test_S3_create_order_slot_filling(dm):
    r = say(dm, "create a new order", "blue pottery", "6", "20 dec", "yes")
    assert "Which craft" in r[0].text
    assert "How many" in r[1].text
    assert "due date" in r[2].text
    assert "Please confirm" in r[3].text and "6 x Blue pottery vase" in r[3].text
    assert r[4].statuses == ["SUCCESS"] and "ORD-1006" in r[4].text
    assert db.get_order(dm.conn, "ORD-1006")["quantity"] == 6


def test_S4_record_qc_and_progress(dm):
    r = dm.handle("colour fastness test passed for ORD-1002")
    assert r.statuses == ["SUCCESS"] and "Next stage: 'Warping'" in r.text


def test_S5_flag_incomplete(dm):
    r = dm.handle("which orders have missing steps")
    assert r.text.index("ORD-1004") < r.text.index("ORD-1002") and "QC FAILED" in r.text


def test_S6_dispatch_needs_approval_then_simulated(dm):
    r = say(dm, "dispatch ORD-1003", "yes")
    assert r[0].statuses == ["PENDING_APPROVAL"]
    assert r[1].statuses == ["SIMULATED"] and "no real shipment" in r[1].text


# ---------------------------------------------------------------- multi-turn context
def test_MT1_context_carried_without_repeating_order(dm):
    """Follow-ups reuse ORD-1002 without the user repeating the id."""
    r = say(dm, "status of ORD-1002", "colour fastness test passed", "mark the next stage done", "used 2 kg silk yarn")
    for reply in r[1:]:
        assert reply.context_used and "ORD-1002" in reply.text
        assert "Which order" not in reply.text
    assert r[2].statuses == ["SUCCESS"] and "Warping" in r[2].text
    assert r[3].statuses == ["SUCCESS"]


def test_MT2_no_re_asking_previously_given_slots(dm):
    r = say(dm, "new order for 4 madhubani paintings", "next week")
    assert "How many" not in r[0].text and "Which craft" not in r[0].text
    assert "Please confirm" in r[1].text and "4 x Madhubani painting" in r[1].text


def test_MT3_state_persists_across_restart(conn, shared_nlu):
    a = DialogueManager(conn, "persist", nlu=shared_nlu)
    a.handle("status of ORD-1001")
    b = DialogueManager(conn, "persist", nlu=shared_nlu)    # simulates app restart
    r = b.handle("mark it done")
    assert r.context_used and "Painting" in r.text


def test_MT4_proposed_stage_requires_confirmation(dm):
    r = say(dm, "status of ORD-1005", "mark it done", "no")
    assert "Yarn preparation" in r[1].text and "(yes/no)" in r[1].text
    assert "Nothing was changed" in r[2].text
    assert db.order_stages(dm.conn, "ORD-1005")[0]["status"] == "pending"


# ---------------------------------------------------------------- negative / edge tests
def test_N1_unknown_order_recovers(dm):
    """Unknown order id is rejected; a later valid id continues the same task."""
    r = say(dm, "mark weaving done for ORD-1099", "ORD-1002")
    assert "couldn't find ORD-1099" in r[0].text and "Which order" in r[0].text
    assert r[1].statuses == ["FAILED"]   # weaving still blocked by earlier stages for 1002 - honest failure


def test_N2_wrong_material_for_craft(dm):
    r = dm.handle("used 10 kg brass scrap on ORD-1002")
    assert r.statuses == ["FAILED"] and "not an approved material" in r.text


def test_N3_unavailable_tool(dm, monkeypatch):
    monkeypatch.setenv("CRAFTTRACK_SIMULATE_OUTAGE", "courier")
    r = say(dm, "dispatch ORD-1003", "yes")
    assert r[1].statuses == ["FAILED"] and "NOT completed" in r[1].text and "SIMULATED" not in r[1].text


def test_N4_empty_long_gibberish_and_out_of_scope(dm):
    assert "didn't catch" in dm.handle("   ").text
    assert "too long" in dm.handle("x" * 600).text
    assert "not sure what you mean" in dm.handle("qwzx plok trrr").text
    assert "outside what I can help with" in dm.handle("what's the weather in bengaluru").text


def test_N5_ambiguous_request_asks_clarification(dm):
    r = dm.handle("mark it done")            # no order in context yet
    assert "Which order" in r.text


def test_N6_invalid_stage_name_lists_valid_ones(dm):
    r = dm.handle("mark glazing done for ORD-1002")
    assert "not a stage of Handloom silk saree" in r.text and "Weaving" in r.text


def test_N7_past_due_date_rejected_and_reasked(dm):
    r = say(dm, "new order for 2 silk sarees due 2026-11-01", "in 2 weeks", "yes")
    assert "in the past" in r[0].text and "due date" in r[0].text
    assert "Please confirm" in r[1].text and "2026-12-24" in r[1].text
    assert r[2].statuses == ["SUCCESS"]


def test_N8_cancel_mid_slot_filling(dm):
    r = say(dm, "create a new order", "cancel")
    assert "Cancelled" in r[1].text and dm.state["pending"] is None


def test_N9_repeated_unclear_answers_drop_task(dm):
    r = say(dm, "create a new order", "blah", "blah blah")
    assert "didn't get that" in r[1].text and "dropped that request" in r[2].text


def test_N10_units_pluralised_in_stock_reply(dm):
    r = dm.handle("used 1 spool of zari thread on ORD-1002")
    assert r.statuses == ["SUCCESS"] and "4 spools" in r.text


# ---------------------------------------------------------------- Member 4: grounded next-steps, meta-commands, NLG/CLI helpers
def test_M4_whats_next_needs_focus(dm):
    r = dm.handle("what's next")
    assert r.intent == "next_steps" and "don't have an order in focus" in r.text


def test_M4_whats_next_reuses_active_order(dm):
    dm.handle("status of ORD-1002")
    r = dm.handle("what's next")
    assert r.intent == "next_steps" and r.context_used
    assert "ORD-1002" in r.text and "Colour fastness" in r.text
    assert any("passed" in s.lower() for s in r.suggestions)


def test_M4_whats_next_named_order(dm):
    r = dm.handle("what's next for ORD-1003")
    assert r.intent == "next_steps" and "ORD-1003" in r.text
    assert dm.state["active_order"] == "ORD-1003"


def test_M4_summary_and_repeat(dm):
    dm.handle("status of ORD-1002")
    summary = dm.handle("summary")
    assert summary.intent == "session_summary" and "ORD-1002" in summary.text and "Turns so far" in summary.text
    repeated = dm.handle("repeat")
    assert repeated.intent == "repeat" and repeated.text == summary.text


def test_M4_slash_state_history_reset(dm):
    dm.handle("status of ORD-1002")
    assert "active_order=ORD-1002" in dm.handle("/state").text
    assert "T1" in dm.handle("/history").text
    reset = dm.handle("/reset")
    assert reset.intent == "reset" and dm.state["active_order"] is None and dm.state["turn"] == 0


def test_M4_meta_does_not_drop_open_confirmation(dm):
    pending = dm.handle("dispatch ORD-1003")
    assert pending.statuses == ["PENDING_APPROVAL"]
    dm.handle("what's next")
    assert dm.state["awaiting_confirmation"]["action"] == "approve_dispatch"
    done = dm.handle("yes")
    assert done.statuses == ["SIMULATED"]


def test_M4_nlg_next_actions_and_unknown_stock():
    progress = {
        "order_id": "ORD-1002",
        "stages": [
            {"seq": 1, "stage": "Dyeing", "status": "done", "checkpoint": "Colour fastness test", "qc": "missing"},
            {"seq": 2, "stage": "Warping", "status": "pending", "checkpoint": None, "qc": None},
        ],
        "next_stage": {"seq": 2, "stage": "Warping"},
        "missing": ["QC"],
    }
    acts = nlg.next_actions(progress)
    assert acts[0][1] == "Colour fastness test passed for ORD-1002"
    assert nlg.extract_order_id("next for ord-1002 please") == "ORD-1002"
    assert "don't stock" in nlg.render_stock([{"name": "silk yarn", "stock": 1, "unit": "kg", "reorder_level": 2}], "brass scrap")
    painted = nlg.colorize_status_tags("[FAILED] blocked")
    assert "\033[31m" in painted and "[FAILED]" in painted


def test_M4_cli_prompt_and_parser():
    class FakeDM:
        state = {"active_order": "ORD-1002", "turn": 4}

    assert "ORD-1002" in crafttrack_cli.prompt_label(FakeDM())
    assert "[FAILED]" in crafttrack_cli.format_bot_line("[FAILED] no", color=False)
    args = crafttrack_cli.build_parser().parse_args(["--once", "help", "--no-color"])
    assert args.once == "help" and args.no_color
