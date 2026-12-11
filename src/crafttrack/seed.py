"""Synthetic seed data (Member 2).

All data is synthetic: no real customers, artisans or personal data. Customer references
are opaque codes (CUST-xx). Due dates are relative to config.today() so the dataset stays
meaningful whenever it is run; set CRAFTTRACK_TODAY for byte-for-byte reproducible runs.

Run:  python -m crafttrack.seed            (creates/resets data/crafttrack.db)
"""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from . import config, db

CRAFTS = [
    # code, name, aliases
    ("HLS", "Handloom silk saree", "saree,sari,silk saree,handloom,silk"),
    ("BPV", "Blue pottery vase", "blue pottery,pottery,vase,vases,ceramic vase"),
    ("DHK", "Dhokra brass figurine", "dhokra,brass,figurine,figurines,brass figurine"),
    ("MDP", "Madhubani painting", "madhubani,painting,paintings,mithila"),
]

# craft_code -> list of (stage_name, qc_checkpoint or None)
STAGES = {
    "HLS": [
        ("Yarn preparation", None),
        ("Dyeing", "Colour fastness test"),
        ("Warping", None),
        ("Weaving", "Weave density and defect check"),
        ("Finishing", "Final inspection"),
    ],
    "BPV": [
        ("Clay preparation", None),
        ("Moulding", None),
        ("Drying", "Crack check"),
        ("Painting", None),
        ("Glazing and firing", "Glaze and firing check"),
        ("Final packing", "Final inspection"),
    ],
    "DHK": [
        ("Clay core", None),
        ("Wax modelling", "Wax detail check"),
        ("Mould casting", None),
        ("Metal pouring", None),
        ("Polishing", "Final inspection"),
    ],
    "MDP": [
        ("Paper preparation", None),
        ("Outline drawing", None),
        ("Colour filling", "Pigment and line check"),
        ("Framing", "Final inspection"),
    ],
}

MATERIALS = [
    # name, unit, stock, reorder_level
    ("silk yarn", "kg", 12, 4),
    ("natural dye", "litre", 8, 2),
    ("zari thread", "spool", 5, 6),          # deliberately below reorder level
    ("quartz clay mix", "kg", 40, 10),
    ("cobalt oxide pigment", "g", 500, 100),
    ("glaze", "litre", 6, 2),
    ("beeswax", "kg", 3, 1),
    ("brass scrap", "kg", 25, 5),
    ("river clay", "kg", 30, 5),
    ("handmade paper", "sheet", 50, 10),
    ("natural pigment", "ml", 900, 200),
    ("wooden frame", "piece", 6, 4),
]

CRAFT_MATERIALS = {
    "HLS": ["silk yarn", "natural dye", "zari thread"],
    "BPV": ["quartz clay mix", "cobalt oxide pigment", "glaze"],
    "DHK": ["beeswax", "brass scrap", "river clay"],
    "MDP": ["handmade paper", "natural pigment", "wooden frame"],
}


def _due_date(reference_date: date, days: int) -> str:
    return (reference_date + timedelta(days=days)).isoformat()


def seed(conn: sqlite3.Connection) -> None:
    """Drop all rows and load the reference + demo dataset."""
    db.init_schema(conn)
    with conn:
        for table in (
            "action_log", "dialogue_sessions", "material_usage", "quality_checks",
            "order_stages", "orders", "craft_materials", "materials",
            "stage_templates", "craft_types",
        ):
            conn.execute(f"DELETE FROM {table}")
        conn.executemany("INSERT INTO craft_types VALUES (?, ?, ?)", CRAFTS)
        for code, stages in STAGES.items():
            for i, (name, qc) in enumerate(stages, start=1):
                conn.execute(
                    "INSERT INTO stage_templates VALUES (?, ?, ?, ?)", (code, i, name, qc)
                )
        conn.executemany("INSERT INTO materials VALUES (?, ?, ?, ?)", MATERIALS)
        for code, mats in CRAFT_MATERIALS.items():
            for m in mats:
                conn.execute("INSERT INTO craft_materials VALUES (?, ?)", (code, m))

    t = config.today()

    # ORD-1001: pottery, mid-production, drying done but crack check not yet recorded
    o1 = db.insert_order(conn, "CUST-11", "BPV", 6, _due_date(t, 12))
    for s in (1, 2, 3):
        db.mark_stage_done(conn, o1, s)

    # ORD-1002: saree, due soon, dyeing done but colour-fastness QC missing (blocks warping)
    o2 = db.insert_order(conn, "CUST-07", "HLS", 2, _due_date(t, 5))
    for s in (1, 2):
        db.mark_stage_done(conn, o2, s)

    # ORD-1003: dhokra, everything complete and passed -> eligible for dispatch
    o3 = db.insert_order(conn, "CUST-23", "DHK", 10, _due_date(t, 20))
    for s in range(1, 6):
        db.mark_stage_done(conn, o3, s)
    db.insert_qc(conn, o3, 2, "Wax detail check", "pass", "Fine detailing intact")
    db.insert_qc(conn, o3, 5, "Final inspection", "pass", "Finish uniform")
    db.set_order_status(conn, o3, "ready_for_dispatch")

    # ORD-1004: madhubani, all stages done but final inspection FAILED -> rework
    o4 = db.insert_order(conn, "CUST-15", "MDP", 4, _due_date(t, 3))
    for s in range(1, 5):
        db.mark_stage_done(conn, o4, s)
    db.insert_qc(conn, o4, 3, "Pigment and line check", "pass", "")
    db.insert_qc(conn, o4, 4, "Final inspection", "fail", "Frame corner joint loose on 2 pieces")
    db.set_order_status(conn, o4, "rework_required")

    # ORD-1005: new saree order, nothing started
    db.insert_order(conn, "CUST-31", "HLS", 1, _due_date(t, 30))

    # some material usage history
    db.record_material_usage(conn, o1, "quartz clay mix", 9)
    db.record_material_usage(conn, o2, "silk yarn", 3.5)
    db.record_material_usage(conn, o3, "brass scrap", 8)


def main() -> None:
    conn = db.connect(config.DB_PATH)
    seed(conn)
    print(f"Seeded database at {config.DB_PATH}")
    for o in db.list_orders(conn):
        print(f"  {o['order_id']}  {o['craft_code']}  qty={o['quantity']}  due={o['due_date']}  {o['status']}")


if __name__ == "__main__":
    main()
