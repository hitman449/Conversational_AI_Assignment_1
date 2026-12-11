"""Streamlit chat UI for CraftTrack (Member 4).

Run:  streamlit run app.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from crafttrack import config, db, rules, seed  # noqa: E402
from crafttrack.dialogue import REQUIRED, DialogueManager  # noqa: E402
from crafttrack.nlg import render_next_steps, render_transcript  # noqa: E402
from crafttrack.nlu import NLU  # noqa: E402

# Wide layout: chat on the left, live tables on the right.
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


def _apply_reply(prompt: str, reply) -> None:
    st.session_state.messages.append({"role": "user", "content": prompt})
    meta = f"intent: {reply.intent} ({reply.confidence:.2f})" + (" | context reused" if reply.context_used else "")
    st.session_state.messages.append(
        {
            "role": "assistant",
            "content": reply.text,
            "statuses": reply.statuses,
            "meta": meta,
            "suggestions": reply.suggestions,
        }
    )
    if reply.statuses:
        st.session_state.toast = f"{reply.statuses[0]} · {reply.intent}"
    st.rerun()


conn = get_conn()
nlu = get_nlu(conn)

if "session_id" not in st.session_state:
    st.session_state.session_id = st.query_params.get("session", "web-demo")
    st.session_state.messages = []
dm = DialogueManager(conn, st.session_state.session_id, nlu=nlu)

_toast = st.session_state.pop("toast", None)
if _toast:
    st.toast(_toast)

# ------------------------------------------------------------------ sidebar (session + dialogue state)
with st.sidebar:
    st.header("CraftTrack")
    st.caption("Traditional craft production order & quality-tracking assistant - Group 68")
    st.markdown(f"**Session:** `{dm.session_id}`  \n**Reference date:** {config.today()}")
    s = dm.state
    m1, m2 = st.columns(2)
    m1.metric("Turn", s["turn"])
    m2.metric("Focus", s["active_order"] or "—")
    st.subheader("Dialogue state")
    st.markdown(f"- Active order: **{s['active_order'] or '-'}**")
    if s["pending"]:
        intent = s["pending"]["intent"]
        need = REQUIRED.get(intent, [])
        filled = [k for k in need if k in s["pending"]["slots"]]
        st.markdown(
            f"- Pending task: `{intent}`  \n  slots: `{s['pending']['slots']}`  \n  asking: `{s['pending']['asked']}`"
        )
        if need:
            st.progress(len(filled) / len(need), text=f"Slots {len(filled)}/{len(need)}")
    if s["awaiting_confirmation"]:
        st.markdown(f"- Awaiting yes/no: `{s['awaiting_confirmation']['action']}`")
    if s["active_order"]:
        progress = rules.order_progress(conn, s["active_order"])
        if progress:
            st.subheader("Suggested next")
            st.caption(render_next_steps(progress).replace("\n", "  \n"))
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
    st.download_button(
        "Download transcript",
        data=render_transcript(st.session_state.messages),
        file_name=f"crafttrack-{dm.session_id}.md",
        mime="text/markdown",
        use_container_width=True,
    )

# ------------------------------------------------------------------ main area (chat | orders / log / stock)
chat_col, data_col = st.columns([3, 2])

with chat_col:
    st.title("CraftTrack assistant")
    if not st.session_state.messages:
        st.info(
            "Try: *status of ORD-1002* -> *what's next* -> *colour fastness test passed* -> "
            "*which orders have missing steps*"
        )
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

    examples = [
        "status of ORD-1002",
        "what's next",
        "colour fastness test passed",
        "which orders have missing steps",
        "dispatch ORD-1003",
    ]
    last = st.session_state.messages[-1] if st.session_state.messages else None
    extra = (last.get("suggestions") or []) if last and last.get("role") == "assistant" else []
    chips = extra[:3] + [ex for ex in examples if ex not in extra]
    cols = st.columns(min(4, len(chips)))
    clicked = next((ex for c, ex in zip(cols, chips) if c.button(ex, use_container_width=True)), None)

    if prompt := (st.chat_input("Ask about an order, a stage, a quality check or materials...") or clicked):
        _apply_reply(prompt, dm.handle(prompt))

with data_col:
    st.subheader("Orders")
    issues_only = st.checkbox("Show only orders with outstanding steps", value=False)
    rows = []
    for o in db.list_orders(conn):
        p = rules.order_progress(conn, o["order_id"])
        n_issues = len(p["missing"])
        if issues_only and n_issues == 0:
            continue
        rows.append({
            "order": o["order_id"], "craft": o["craft_code"], "qty": o["quantity"], "due": o["due_date"],
            "progress": f"{p['done_count']}/{p['total_stages']}", "status": o["status"],
            "issues": n_issues,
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
    low = mats[mats["low"]]["name"].tolist() if not mats.empty else []
    if low:
        st.warning("Low stock: " + ", ".join(low))
