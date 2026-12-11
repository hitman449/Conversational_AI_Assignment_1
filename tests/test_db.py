"""Member 2 - data layer tests."""
from crafttrack import db


def test_order_history_is_chronological_and_complete(conn):
    hist = db.order_history(conn, "ORD-1004")
    kinds = [h["kind"] for h in hist]
    assert kinds.count("stage") == 4 and kinds.count("qc") == 2
    assert [h["ts"] for h in hist] == sorted(h["ts"] for h in hist)
    assert any("Frame corner joint loose" in h["detail"] for h in hist)

