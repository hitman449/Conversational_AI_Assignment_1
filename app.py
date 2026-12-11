"""Streamlit chat UI for CraftTrack (Member 4).

Run:  streamlit run app.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from crafttrack import config, db, rules, seed  # noqa: E402
from crafttrack.dialogue import DialogueManager  # noqa: E402
from crafttrack.nlu import NLU  # noqa: E402

st.set_page_config(page_title="CraftTrack - Group 68", page_icon=None, layout="wide")

STATUS_COLOURS = {"SUCCESS": "green", "SIMULATED": "blue", "FAILED": "red", "PENDING_APPROVAL": "orange"}


@st.cache_resource
def get_conn():
    conn = db.connect(config.DB_PATH)
    db.init_schema(conn)
    if not db.list_crafts(conn):
        seed.seed(conn)
    return conn


@st.cache_resource
def get_nlu(_conn):
    return NLU(_conn)


conn = get_conn()
nlu = get_nlu(conn)

if "session_id" not in st.session_state:
    st.session_state.session_id = st.query_params.get("session", "web-demo")
    st.session_state.messages = []
dm = DialogueManager(conn, st.session_state.session_id, nlu=nlu)

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.header("CraftTrack")
    st.caption("Traditional craft production order & quality-tracking assistant - Group 68")
    st.markdown(f"**Session:** `{dm.session_id}`  \n**Reference date:** {config.today()}")
    s = dm.state
    st.subheader("Dialogue state")
    st.markdown(f"- Active order: **{s['active_order'] or '-'}**")
    if s["pending"]:
        st.markdown(f"- Pending task: `{s['pending']['intent']}`  \n  slots: `{s['pending']['slots']}`  \n  asking: `{s['pending']['asked']}`")
    if s["awaiting_confirmation"]:
        st.markdown(f"- Awaiting yes/no: `{s['awaiting_confirmation']['action']}`")
    st.markdown(f"- Turn: {s['turn']}")
    c1, c2 = st.columns(2)
    if c1.button("Clear chat"):
        dm.reset()
        st.session_state.messages = []
        st.rerun()
    if c2.button("Reset demo data"):
        seed.seed(conn)
        dm.reset()
        st.session_state.messages = []
        st.rerun()

# ------------------------------------------------------------------ main area
chat_col, data_col = st.columns([3, 2])

with chat_col:
    st.title("CraftTrack assistant")
    if not st.session_state.messages:
        st.info("Try: *status of ORD-1002* -> *mark warping done for it* -> *colour fastness test passed* -> *which orders have missing steps*")
    for m in st.session_state.messages:
        with st.chat_message(m["role"]):
            if m.get("statuses"):
                st.markdown(" ".join(f":{STATUS_COLOURS.get(x, 'gray')}-background[{x}]" for x in m["statuses"]))
            if m["role"] == "assistant":
                st.code(m["content"], language=None, wrap_lines=True)
            else:
                st.markdown(m["content"])
            if m.get("meta"):
                st.caption(m["meta"])

    examples = ["status of ORD-1002", "colour fastness test passed", "which orders have missing steps", "dispatch ORD-1003"]
    cols = st.columns(len(examples))
    clicked = next((ex for c, ex in zip(cols, examples) if c.button(ex, use_container_width=True)), None)

    if prompt := (st.chat_input("Ask about an order, a stage, a quality check or materials...") or clicked):
        st.session_state.messages.append({"role": "user", "content": prompt})
        reply = dm.handle(prompt)
        meta = f"intent: {reply.intent} ({reply.confidence:.2f})" + (" | context reused" if reply.context_used else "")
        st.session_state.messages.append(
            {"role": "assistant", "content": reply.text, "statuses": reply.statuses, "meta": meta}
        )
        st.rerun()

with data_col:
    st.subheader("Orders")
    rows = []
    for o in db.list_orders(conn):
        p = rules.order_progress(conn, o["order_id"])
        rows.append({
            "order": o["order_id"], "craft": o["craft_code"], "qty": o["quantity"], "due": o["due_date"],
            "progress": f"{p['done_count']}/{p['total_stages']}", "status": o["status"],
            "issues": len(p["missing"]),
        })
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

    st.subheader("Action log")
    log = [dict(r) for r in db.recent_actions(conn, 12)]
    if log:
        st.dataframe(pd.DataFrame(log)[["ts", "action", "status", "message"]], hide_index=True, use_container_width=True)
    else:
        st.caption("No actions yet.")

    st.subheader("Material stock")
    mats = pd.DataFrame([dict(m) for m in db.list_materials(conn)])
    mats["low"] = mats["stock"] <= mats["reorder_level"]
    st.dataframe(mats, hide_index=True, use_container_width=True)
