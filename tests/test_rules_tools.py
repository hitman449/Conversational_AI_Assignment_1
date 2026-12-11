"""Member 2 + Member 3 - data layer, rules engine and tool execution status tests."""
from datetime import date

from crafttrack import db, rules
from crafttrack.tools import ActionStatus, Tools


def test_seed_loaded(conn):
    assert len(db.list_orders(conn)) == 5
    assert len(db.list_crafts(conn)) == 4


def test_create_order_copies_stage_template(conn):
    oid = db.insert_order(conn, "CUST-99", "MDP", 2, "2026-12-30")
    assert [s["stage_name"] for s in db.order_stages(conn, oid)] == \
        ["Paper preparation", "Outline drawing", "Colour filling", "Framing"]


def test_r1_stage_order_enforced(conn):
    r = rules.check_complete_stage(conn, "ORD-1005", 3)
    assert not r.ok and any("R1" in x for x in r.reasons)


def test_r2_missing_qc_blocks_next_stage(conn):
    r = rules.check_complete_stage(conn, "ORD-1002", 3)
    assert not r.ok and any("Colour fastness" in x for x in r.reasons)


def test_r3_qc_only_after_stage_done(conn):
    assert not rules.check_qc(conn, "ORD-1002", 4).ok          # weaving not done
    assert not rules.check_qc(conn, "ORD-1002", 1).ok          # yarn prep has no checkpoint
    assert rules.check_qc(conn, "ORD-1002", 2).ok


def test_r4_material_rules(conn):
    assert not rules.check_material(conn, "ORD-1002", "brass scrap", 1).ok   # wrong craft
    assert not rules.check_material(conn, "ORD-1002", "zari thread", 50).ok  # insufficient stock
    assert rules.check_material(conn, "ORD-1002", "zari thread", 1).ok


def test_r5_dispatch_requires_everything(conn):
    assert not rules.check_dispatch(conn, "ORD-1004").ok   # failed final inspection
    assert rules.check_dispatch(conn, "ORD-1003").ok


def test_r7_new_order_validation(conn):
    assert not rules.validate_new_order(conn, "BPV", 0, date(2026, 12, 20)).ok
    assert not rules.validate_new_order(conn, "BPV", 3, date(2026, 12, 1)).ok
    assert not rules.validate_new_order(conn, "XXX", 3, date(2026, 12, 20)).ok
    assert rules.validate_new_order(conn, "BPV", 3, date(2026, 12, 20)).ok


def test_incomplete_orders_flagged_failed_first(conn):
    flagged = rules.find_incomplete_orders(conn)
    assert flagged[0]["order_id"] == "ORD-1004" and flagged[0]["qc_failed"]
    assert "ORD-1003" not in {f["order_id"] for f in flagged}


def test_failed_action_changes_nothing_and_is_logged(conn):
    t = Tools(conn, "t")
    res = t.complete_stage("ORD-1002", 3)
    assert res.status == ActionStatus.FAILED
    assert db.order_stages(conn, "ORD-1002")[2]["status"] == "pending"
    assert db.recent_actions(conn, 1)[0]["status"] == "FAILED"


def test_qc_fail_then_pass_updates_status(conn):
    t = Tools(conn, "t")
    assert t.record_qc("ORD-1001", 3, "fail", "hairline crack").data["order_status"] == "rework_required"
    assert t.record_qc("ORD-1001", 3, "pass").data["order_status"] == "in_production"


def test_material_stock_deducted(conn):
    before = db.get_material(conn, "silk yarn")["stock"]
    res = Tools(conn, "t").log_material("ORD-1002", "silk yarn", 2)
    assert res.status == ActionStatus.SUCCESS
    assert db.get_material(conn, "silk yarn")["stock"] == before - 2


def test_dispatch_two_step_statuses(conn):
    t = Tools(conn, "t")
    assert t.request_dispatch("ORD-1003").status == ActionStatus.PENDING_APPROVAL
    assert db.get_order(conn, "ORD-1003")["status"] == "pending_dispatch_approval"
    res = t.approve_dispatch("ORD-1003")
    assert res.status == ActionStatus.SIMULATED and "no real shipment" in res.message
    assert db.get_order(conn, "ORD-1003")["status"] == "dispatched_simulated"
    # frozen afterwards (R6)
    assert t.log_material("ORD-1003", "beeswax", 1).status == ActionStatus.FAILED


def test_unavailable_courier_tool_fails_gracefully(conn, monkeypatch):
    monkeypatch.setenv("CRAFTTRACK_SIMULATE_OUTAGE", "courier")
    t = Tools(conn, "t")
    t.request_dispatch("ORD-1003")
    res = t.approve_dispatch("ORD-1003")
    assert res.status == ActionStatus.FAILED and "NOT completed" in res.message
    assert db.get_order(conn, "ORD-1003")["status"] == "ready_for_dispatch"   # rolled back


def test_r8_no_material_logging_during_rework(conn):
    r = rules.check_material(conn, "ORD-1004", "handmade paper", 1)
    assert not r.ok and any("R8" in x for x in r.reasons)
    Tools(conn, "t").record_qc("ORD-1004", 4, "pass", "joints reglued")
    assert rules.check_material(conn, "ORD-1004", "handmade paper", 1).ok
