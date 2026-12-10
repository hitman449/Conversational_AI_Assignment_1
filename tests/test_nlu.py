"""Member 1 - NLU tests."""
import json
from datetime import date
from pathlib import Path

import pytest

from crafttrack.nlu import parse_date

HOLDOUT = json.loads((Path(__file__).parent / "data" / "nlu_holdout.json").read_text())


def test_holdout_intent_accuracy(shared_nlu):
    correct = sum(shared_nlu.parse(t).intent == y for t, y in HOLDOUT)
    acc = correct / len(HOLDOUT)
    assert acc >= 0.85, f"hold-out intent accuracy {acc:.2f} below 0.85"


@pytest.mark.parametrize("text,expected", [
    ("status of ORD-1002", {"order_id": "ORD-1002"}),
    ("used 2 kg silk yarn on ORD-1002", {"order_id": "ORD-1002", "material": "silk yarn", "quantity": 2.0}),
    ("new order for 3 blue pottery vases due 20 december for CUST-40",
     {"craft_code": "BPV", "quantity": 3.0, "due_date": date(2026, 12, 20), "customer_ref": "CUST-40"}),
    ("colour fastness test passed for ORD-1002", {"checkpoint": "colour fastness test", "qc_result": "pass"}),
    ("final inspection failed because frame joint loose", {"qc_result": "fail", "notes": "frame joint loose"}),
    ("Mark weving done for 1002", {"order_id": "ORD-1002", "stage": "weaving"}),   # typo tolerance
    ("mark it done", {"reference": True}),
])
def test_entities(shared_nlu, text, expected):
    ent = shared_nlu.parse(text).entities
    for k, v in expected.items():
        assert ent.get(k) == v, f"{k}: {ent.get(k)!r} != {v!r} in {ent}"


def test_order_number_not_read_as_quantity(shared_nlu):
    ent = shared_nlu.parse("used 4 sheets of handmade paper on ORD-1004").entities
    assert ent["quantity"] == 4.0 and ent["order_id"] == "ORD-1004"


@pytest.mark.parametrize("text,expected", [
    ("2026-12-20", date(2026, 12, 20)),
    ("20/12/2026", date(2026, 12, 20)),
    ("due 15 jan", date(2027, 1, 15)),       # month already passed this year -> next year
    ("dec 24", date(2026, 12, 24)),
    ("tomorrow", date(2026, 12, 11)),
    ("in 10 days", date(2026, 12, 20)),
    ("next week", date(2026, 12, 17)),
    ("31/02/2026", None),                    # invalid date handled, no exception
])
def test_parse_date(text, expected):
    assert parse_date(text, today=date(2026, 12, 10)) == expected


def test_gibberish_is_low_confidence(shared_nlu):
    assert shared_nlu.parse("qwzx plok trrr").intent == "unclear"
