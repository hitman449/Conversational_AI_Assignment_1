"""Dialogue manager (Member 4).

Frame-based dialogue manager with explicit, persisted state:

  active_order           order currently in focus (set when the user names one; reused for
                         "it", "that order", or any order-scoped request with no id)
  pending                {intent, slots, asked}: a task waiting for missing slots
  awaiting_confirmation  {action, params}: an action proposed by the bot, waiting for yes/no
  history                last 10 turns (for the UI and debugging)

Policy per turn
  1. NLU -> intent + entities.
  2. If a confirmation is open: yes -> execute, no/cancel -> abandon (nothing changed).
  3. If a slot-filling frame is open and the user supplies a missing slot, fill it, unless
     they clearly switched to a different task.
  4. Resolve the order from the message or from context; never re-ask for something already given.
  5. Ask one targeted clarification question for the first missing slot.
  6. When complete, call the tool layer and render the explicit execution status.

State is stored in SQLite (dialogue_sessions) after every turn so a session survives a
page refresh / app restart.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

from . import config, db, nlg, rules
from .nlu import NLU, NLUResult
from .tools import ActionResult, ActionStatus, Tools

_META_EXACT = {
    "what's next": "next_steps",
    "whats next": "next_steps",
    "what next": "next_steps",
    "next step": "next_steps",
    "what should i do": "next_steps",
    "suggested next": "next_steps",
    "summary": "session_summary",
    "session summary": "session_summary",
    "where were we": "session_summary",
    "repeat": "repeat",
    "say that again": "repeat",
    "/state": "state",
    "/history": "history",
    "/reset": "reset",
}

REQUIRED = {
    "order_status": ["order_id"],
    "create_order": ["craft_code", "quantity", "due_date"],
    "complete_stage": ["order_id", "stage"],
    "record_qc": ["order_id", "stage", "qc_result"],
    "log_material": ["order_id", "material", "quantity"],
    "dispatch_order": ["order_id"],
}
# Intents that start (or switch to) a full task rather than filling a slot.
TASK_INTENTS = set(REQUIRED) | {"list_orders", "flag_incomplete", "check_stock"}

QUESTIONS = {
    "order_id": "Which order is this for? (e.g. ORD-1002)",
    "craft_code": "Which craft is the order for? Options: {crafts}.",
    "quantity": "How many pieces?",
    "due_date": "What is the due date? (e.g. 20 Dec, 2026-12-20, or 'in 10 days')",
    "stage": "Which stage? {order} stages: {stages}.",
    "qc_result": "Did the '{checkpoint}' check pass or fail? (add a reason if it failed)",
    "material": "Which material was used? Approved for this craft: {materials}.",
}
MATERIAL_QTY_Q = "How much {material} was used (in {unit})?"


@dataclass
class Reply:
    text: str
    intent: str
    confidence: float
    statuses: list[str] = field(default_factory=list)
    context_used: bool = False
    state: dict = field(default_factory=dict)
    suggestions: list[str] = field(default_factory=list)


def new_state(session_id: str) -> dict:
    return {
        "session_id": session_id,
        "turn": 0,
        "active_order": None,
        "pending": None,
        "awaiting_confirmation": None,
        "failed_clarifications": 0,
        "history": [],
    }


class DialogueManager:
    def __init__(self, conn, session_id: Optional[str] = None, nlu: Optional[NLU] = None):
        self.conn = conn
        self.session_id = session_id or f"S-{uuid.uuid4().hex[:8]}"
        self.nlu = nlu or NLU(conn)
        self.tools = Tools(conn, self.session_id)
        self.state = db.load_session(conn, self.session_id) or new_state(self.session_id)

    # ================================================================ public API
    def handle(self, text: str) -> Reply:
        """Parse one user utterance, update persisted state, and return a Reply."""
        text = (text or "").strip()
        meta = self._meta_kind(text)
        if meta == "reset":
            self.reset()
            reply = Reply(
                "Dialogue context cleared (the database is unchanged). How can I help?",
                "reset", 1.0,
            )
            db.save_session(self.conn, self.session_id, self.state)
            reply.state = {k: v for k, v in self.state.items() if k != "history"}
            return reply
        self.state["turn"] += 1
        if not text:
            reply = Reply("I didn't catch anything - type a request, or 'help' to see what I can do.", "empty", 0.0)
        elif len(text) > 500:
            reply = Reply("That message is too long for me to process (max 500 characters). Could you shorten it?", "too_long", 0.0)
        elif meta:
            reply = self._handle_meta(meta, text)
        else:
            try:
                reply = self._handle(self.nlu.parse(text))
            except Exception as exc:  # last-resort guard: never crash the UI, never claim success
                db.log_action(self.conn, self.session_id, "dialogue_error", {"text": text}, "FAILED", repr(exc))
                self.state["pending"] = None
                self.state["awaiting_confirmation"] = None
                reply = Reply(
                    "[FAILED] Something went wrong while processing that request, so nothing was changed. "
                    "Please try again or rephrase.", "error", 0.0, ["FAILED"],
                )
        self.state["history"] = (self.state["history"] + [
            {"turn": self.state["turn"], "user": text, "bot": reply.text, "intent": reply.intent}
        ])[-10:]
        db.save_session(self.conn, self.session_id, self.state)
        reply.state = {k: v for k, v in self.state.items() if k != "history"}
        return reply

    def reset(self) -> None:
        self.state = new_state(self.session_id)
        db.save_session(self.conn, self.session_id, self.state)

    # ================================================================ core policy
    def _handle(self, r: NLUResult) -> Reply:
        st = self.state
        ent = r.entities

        # An explicitly named, existing order becomes the active order for later turns.
        if ent.get("order_id") and db.get_order(self.conn, ent["order_id"]):
            st["active_order"] = ent["order_id"]

        # ---- 1. open confirmation
        conf = st.get("awaiting_confirmation")
        if conf:
            if r.intent == "affirm":
                st["awaiting_confirmation"] = None
                return self._execute(conf["action"], conf["params"], r)
            if r.intent in ("deny", "cancel"):
                st["awaiting_confirmation"] = None
                st["pending"] = None
                if conf["action"] == "approve_dispatch":
                    res = self.tools.reject_dispatch(conf["params"]["order_id"])
                    return self._reply(nlg.render_action(res), r, [res.status.value])
                return self._reply("Okay, I've cancelled that. Nothing was changed.", r)
            # anything else: drop the proposal and treat the message as a new request
            st["awaiting_confirmation"] = None
            if conf["action"] == "approve_dispatch":
                note = f"(Dispatch of {conf['params']['order_id']} is still awaiting approval - say 'dispatch {conf['params']['order_id']}' later to approve.)\n"
            else:
                note = "(I've set aside the previous proposal - nothing was changed.)\n"
            inner = self._handle(r)
            inner.text = note + inner.text
            return inner

        # ---- 2. global intents
        if r.intent == "cancel":
            had = st["pending"] is not None
            st["pending"] = None
            return self._reply("Cancelled. Nothing was changed." if had else "Nothing to cancel. How can I help?", r)
        if r.intent in ("affirm", "deny") and not st["pending"]:
            return self._reply("There's nothing waiting for a yes/no right now. What would you like to do?", r)

        # ---- 3. slot filling for an open frame
        pending = st.get("pending")
        if pending:
            switched = r.intent in TASK_INTENTS and r.intent != pending["intent"] and r.confidence >= 0.6 \
                and not self._fills_missing(pending, ent, r.text)
            if not switched:
                filled = self._merge(pending, ent, r)
                if not filled and r.intent not in (pending["intent"],):
                    st["failed_clarifications"] += 1
                    if st["failed_clarifications"] >= 2:
                        st["pending"] = None
                        st["failed_clarifications"] = 0
                        return self._reply(
                            "I still couldn't get the detail I need, so I've dropped that request (nothing was changed). "
                            "You can start again, or type 'help' for examples.", r)
                    q = self._question(pending)
                    return self._reply("Sorry, I didn't get that. " + q, r)
                st["failed_clarifications"] = 0
                return self._advance(pending, r)
            st["pending"] = None  # user changed topic; fall through to new request

        # ---- 4. new request
        if r.intent == "greet":
            return self._reply("Hello! I'm CraftTrack, your production and quality assistant. Ask me about an order, or type 'help'.", r)
        if r.intent == "goodbye":
            return self._reply("Goodbye! Your session context has been saved.", r)
        if r.intent == "help":
            return self._reply(nlg.HELP_TEXT, r)
        if r.intent == "out_of_scope":
            return self._reply(
                "That's outside what I can help with - I only handle craft production orders, stages, quality checks "
                "and materials. Type 'help' to see examples.", r)
        if r.intent == "unclear":
            return self._clarify_unclear(r)
        if r.intent == "list_orders":
            return self._reply(nlg.render_order_list(db.list_orders(self.conn)), r)
        if r.intent == "flag_incomplete":
            return self._reply(nlg.render_flagged(rules.find_incomplete_orders(self.conn)), r)
        if r.intent == "check_stock":
            return self._reply(nlg.render_stock(db.list_materials(self.conn), ent.get("material")), r)

        if r.intent in REQUIRED:
            frame = {"intent": r.intent, "slots": {}, "asked": None, "context_used": False}
            self._merge(frame, ent, r, initial=True)
            return self._advance(frame, r)

        return self._clarify_unclear(r)

    # ================================================================ frame helpers
    def _fills_missing(self, frame: dict, ent: dict, text: str = "") -> bool:
        """Does this message answer the open question? A bare order id ("ORD-1002") counts;
        a full new request that merely mentions an order ("status of ORD-1002") does not."""
        missing = self._missing(frame)
        if not missing or missing[0] not in ent:
            return False
        return missing[0] != "order_id" or len(text.split()) <= 3

    def _merge(self, frame: dict, ent: dict, r: NLUResult, initial: bool = False) -> bool:
        """Copy relevant entities into the frame. Returns True if any missing slot was filled."""
        before = set(self._missing(frame))
        s = frame["slots"]
        intent = frame["intent"]
        wanted = set(REQUIRED[intent]) | {"customer_ref", "notes", "checkpoint"}
        for k, v in ent.items():
            if k not in wanted:
                continue
            if k == "quantity" and intent == "create_order":
                v = int(v)
            if k == "due_date":
                v = v.isoformat() if isinstance(v, date) else str(v)
            if k == "stage" and intent == "log_material":
                continue
            # don't overwrite already-given values unless the user names a different order explicitly
            if k in s and k != "order_id" and not initial:
                if frame.get("asked") != k:
                    continue
            s[k] = v
        # a bare number answers a "how many / how much" question
        if frame.get("asked") == "quantity" and "quantity" not in s and r.text.strip().replace(".", "", 1).isdigit():
            s["quantity"] = float(r.text) if intent == "log_material" else int(float(r.text))
        after = set(self._missing(frame))
        return len(after) < len(before)

    def _missing(self, frame: dict) -> list[str]:
        s = frame["slots"]
        missing = [k for k in REQUIRED[frame["intent"]] if k not in s]
        if frame["intent"] == "record_qc" and "checkpoint" in s and "stage" in missing:
            missing.remove("stage")
        return missing

    def _resolve_order(self, frame: dict) -> Optional[str]:
        """Fill order_id from context. Returns an error message if the order doesn't exist."""
        s = frame["slots"]
        if "order_id" not in s and "order_id" in REQUIRED[frame["intent"]] and self.state["active_order"]:
            s["order_id"] = self.state["active_order"]
            frame["context_used"] = True
        if "order_id" in s and db.get_order(self.conn, s["order_id"]) is None:
            bad = s.pop("order_id")
            ids = ", ".join(o["order_id"] for o in db.list_orders(self.conn))
            return f"I couldn't find {bad}. Existing orders: {ids}."
        return None

    def _resolve_stage(self, frame: dict) -> Optional[str]:
        """Map stage/checkpoint text to a stage sequence number for the order's craft."""
        s = frame["slots"]
        if "order_id" not in s:
            return None
        p = rules.order_progress(self.conn, s["order_id"])
        if s.get("stage") == "__next__":
            if not p["next_stage"]:
                s.pop("stage")
                return f"All stages of {p['order_id']} are already done."
            s["stage"] = p["next_stage"]["stage"].lower()
        if frame["intent"] == "record_qc" and "checkpoint" in s and "seq" not in s:
            matches = [st for st in p["stages"] if st["checkpoint"] and st["checkpoint"].lower() == s["checkpoint"]]
            if not matches:
                s.pop("checkpoint")
                gates = ", ".join(st["checkpoint"] for st in p["stages"] if st["checkpoint"])
                return f"{p['craft_name']} has no checkpoint by that name. Its checkpoints are: {gates}."
            s["seq"] = matches[0]["seq"]
            s["stage"] = matches[0]["stage"].lower()
        if "stage" in s and "seq" not in s:
            matches = [st for st in p["stages"] if st["stage"].lower() == s["stage"]]
            if not matches:
                bad = s.pop("stage")
                names = ", ".join(st["stage"] for st in p["stages"])
                return f"'{bad.capitalize()}' is not a stage of {p['craft_name']} ({p['order_id']}). Its stages are: {names}."
            s["seq"] = matches[0]["seq"]
        return None

    def _question(self, frame: dict) -> str:
        missing = self._missing(frame)
        slot = missing[0]
        frame["asked"] = slot
        s = frame["slots"]
        if slot == "craft_code":
            crafts = ", ".join(c["name"] for c in db.list_crafts(self.conn))
            return QUESTIONS[slot].format(crafts=crafts)
        if slot == "stage" and "order_id" in s:
            p = rules.order_progress(self.conn, s["order_id"])
            if frame["intent"] == "record_qc":
                gates = [st for st in p["stages"] if st["checkpoint"]]
                txt = ", ".join(f"{g['checkpoint']} (after {g['stage']})" for g in gates)
                return f"Which quality checkpoint for {p['order_id']}? Options: {txt}."
            return QUESTIONS[slot].format(order=p["order_id"], stages=", ".join(st["stage"] for st in p["stages"]))
        if slot == "qc_result":
            p = rules.order_progress(self.conn, s["order_id"])
            cp = next(st["checkpoint"] for st in p["stages"] if st["seq"] == s["seq"])
            return QUESTIONS[slot].format(checkpoint=cp)
        if slot == "material" and "order_id" in s:
            o = db.get_order(self.conn, s["order_id"])
            return QUESTIONS[slot].format(materials=", ".join(db.materials_for_craft(self.conn, o["craft_code"])))
        if slot == "quantity" and frame["intent"] == "log_material" and "material" in s:
            m = db.get_material(self.conn, s["material"])
            return MATERIAL_QTY_Q.format(material=s["material"], unit=m["unit"] if m else "units")
        return QUESTIONS[slot]

    def _advance(self, frame: dict, r: NLUResult) -> Reply:
        st = self.state
        err = self._resolve_order(frame)
        if not err:
            err = self._resolve_stage(frame)
        s = frame["slots"]

        # Proactive suggestions instead of bare questions
        if not err and frame["intent"] == "complete_stage" and "order_id" in s and "stage" not in s:
            p = rules.order_progress(self.conn, s["order_id"])
            if p["next_stage"]:
                nxt = p["next_stage"]
                st["pending"] = None
                st["awaiting_confirmation"] = {"action": "complete_stage", "params": {"order_id": s["order_id"], "seq": nxt["seq"]}}
                prefix = self._ctx_prefix(frame)
                return self._reply(f"{prefix}The next pending stage for {s['order_id']} is '{nxt['stage']}'. Mark it as done? (yes/no)", r, context_used=frame["context_used"])
        if not err and frame["intent"] == "record_qc" and "order_id" in s and "seq" not in s:
            p = rules.order_progress(self.conn, s["order_id"])
            open_gates = [x for x in p["stages"] if x["checkpoint"] and x["status"] == "done" and x["qc"] != "pass"]
            if len(open_gates) == 1:
                s["seq"], s["stage"] = open_gates[0]["seq"], open_gates[0]["stage"].lower()

        # validate the due date as soon as it is given, rather than after confirmation
        if not err and frame["intent"] == "create_order" and "due_date" in s:
            if date.fromisoformat(str(s["due_date"])) < config.today():
                bad = s.pop("due_date")
                err = f"The due date {bad} is in the past (today is {config.today()})."

        if err:
            frame["asked"] = None
            st["pending"] = frame if self._missing(frame) else None
            follow = ""
            if st["pending"]:
                q = self._question(frame)
                # the error already listed the valid options, so keep the follow-up question short
                follow = "\n" + ("Which stage did you mean?" if frame["asked"] == "stage" else q)
            return self._reply(err + follow, r)

        if self._missing(frame):
            st["pending"] = frame
            return self._reply(self._ctx_prefix(frame) + self._question(frame), r, context_used=frame["context_used"])

        # ---- frame complete
        st["pending"] = None
        intent = frame["intent"]
        if intent == "order_status":
            p = rules.order_progress(self.conn, s["order_id"])
            suggestions = [utt for _, utt in nlg.next_actions(p)]
            return self._reply(
                self._ctx_prefix(frame) + nlg.render_progress(p), r,
                context_used=frame["context_used"], suggestions=suggestions,
            )
        if intent == "create_order":
            due = date.fromisoformat(str(s["due_date"]))
            craft = db.get_craft(self.conn, s["craft_code"])
            cust = s.get("customer_ref", "WALK-IN")
            params = {"craft_code": s["craft_code"], "quantity": s["quantity"], "due": due.isoformat(), "customer_ref": cust}
            st["awaiting_confirmation"] = {"action": "create_order", "params": params}
            return self._reply(
                f"Please confirm the new order: {s['quantity']} x {craft['name']}, due {due.isoformat()}, customer {cust}. "
                "Create it? (yes/no)", r)
        if intent == "dispatch_order":
            return self._execute("request_dispatch", {"order_id": s["order_id"]}, r, frame)
        if intent == "complete_stage":
            return self._execute("complete_stage", {"order_id": s["order_id"], "seq": s["seq"]}, r, frame)
        if intent == "record_qc":
            return self._execute("record_qc", {"order_id": s["order_id"], "seq": s["seq"], "result": s["qc_result"], "notes": s.get("notes", "")}, r, frame)
        if intent == "log_material":
            return self._execute("log_material", {"order_id": s["order_id"], "material": s["material"], "qty": float(s["quantity"])}, r, frame)
        return self._clarify_unclear(r)

    # ================================================================ execution
    def _execute(self, action: str, params: dict, r: NLUResult, frame: dict = None) -> Reply:
        t = self.tools
        if action == "create_order":
            res = t.create_order(params["craft_code"], params["quantity"], date.fromisoformat(params["due"]), params["customer_ref"])
            if res.status == ActionStatus.SUCCESS:
                self.state["active_order"] = res.data["order_id"]
        elif action == "complete_stage":
            res = t.complete_stage(params["order_id"], params["seq"])
        elif action == "record_qc":
            res = t.record_qc(params["order_id"], params["seq"], params["result"], params.get("notes", ""))
        elif action == "log_material":
            res = t.log_material(params["order_id"], params["material"], params["qty"])
        elif action == "request_dispatch":
            res = t.request_dispatch(params["order_id"])
            if res.status == ActionStatus.PENDING_APPROVAL:
                self.state["awaiting_confirmation"] = {"action": "approve_dispatch", "params": params}
        elif action == "approve_dispatch":
            res = t.approve_dispatch(params["order_id"])
        else:
            res = ActionResult(action, ActionStatus.FAILED, f"Unknown action '{action}'.")

        text = (self._ctx_prefix(frame) if frame else "") + nlg.render_action(res)
        text += self._after_action(action, res)
        return self._reply(text, r, [res.status.value], context_used=bool(frame and frame.get("context_used")))

    def _after_action(self, action: str, res: ActionResult) -> str:
        """Helpful follow-up line after an action (next step, warnings, approval prompt)."""
        if res.status == ActionStatus.PENDING_APPROVAL:
            return "\nSupervisor: approve dispatch now? (yes = approve, no = withdraw request)"
        if res.status != ActionStatus.SUCCESS:
            return ""
        if action in ("complete_stage", "record_qc"):
            p = res.data.get("progress")
            stage = res.data.get("stage")
            extra = []
            if action == "complete_stage" and stage and stage["checkpoint"]:
                extra.append(f"Quality checkpoint '{stage['checkpoint']}' is now due before the next stage can start.")
            if p and p["next_stage"]:
                extra.append(f"Next stage: '{p['next_stage']['stage']}' ({p['done_count']}/{p['total_stages']} done).")
            elif p and not p["missing"]:
                extra.append("All stages and checkpoints complete - the order is ready for dispatch.")
            if action == "record_qc" and res.data.get("order_status") == "rework_required":
                extra.append("Order moved to 'rework_required'. Record a new passing check after rework.")
            return "\n" + "\n".join(extra) if extra else ""
        if action == "log_material" and res.data.get("low_stock"):
            return f"\nWarning: stock is now {nlg.qty_unit(res.data['remaining'], res.data['unit'])}, at or below reorder level."
        if action == "log_material":
            return f"\nRemaining stock: {nlg.qty_unit(res.data['remaining'], res.data['unit'])}."
        if action == "create_order":
            p = res.data["progress"]
            return f"\nFirst stage: '{p['next_stage']['stage']}'. I'll use {p['order_id']} for follow-up questions."
        return ""

    # ================================================================ meta-commands (dialogue-owned, not NLU)
    def _meta_kind(self, text: str) -> Optional[str]:
        if not text:
            return None
        key = text.lower().strip().rstrip("?.!").replace("\u2019", "'")
        if key in _META_EXACT:
            return _META_EXACT[key]
        if key.startswith("what's next") or key.startswith("whats next") or key.startswith("what next"):
            return "next_steps"
        return None

    def _handle_meta(self, kind: str, text: str) -> Reply:
        st = self.state
        if kind == "repeat":
            hist = st.get("history") or []
            if not hist:
                return Reply("I haven't said anything yet.", "repeat", 1.0)
            return Reply(hist[-1]["bot"], "repeat", 1.0)
        if kind == "session_summary":
            return Reply(nlg.render_session_summary(st), "session_summary", 1.0)
        if kind == "state":
            return Reply(nlg.render_state_debug(st), "state", 1.0)
        if kind == "history":
            return Reply(nlg.render_history(st.get("history") or []), "history", 1.0)
        if kind == "next_steps":
            oid = nlg.extract_order_id(text) or st.get("active_order")
            if not oid:
                return Reply(
                    "I don't have an order in focus yet. Ask about one first, e.g. 'status of ORD-1002', "
                    "or say 'what's next for ORD-1002'.",
                    "next_steps", 1.0,
                )
            progress = rules.order_progress(self.conn, oid)
            if progress is None:
                return Reply(f"I couldn't find {oid}.", "next_steps", 1.0)
            st["active_order"] = oid
            suggestions = [utt for _, utt in nlg.next_actions(progress)]
            body = nlg.render_progress(progress, short=True) + "\n" + nlg.render_next_steps(progress)
            return Reply(body, "next_steps", 1.0, suggestions=suggestions, context_used=nlg.extract_order_id(text) is None)
        return Reply("I didn't recognise that command.", "unclear", 0.0)

    def _ctx_prefix(self, frame: Optional[dict]) -> str:
        if frame and frame.get("context_used"):
            return f"(Using {frame['slots']['order_id']} from earlier in our conversation.)\n"
        return ""

    def _clarify_unclear(self, r: NLUResult) -> Reply:
        options = {
            "order_status": "check an order's status", "complete_stage": "mark a stage done",
            "record_qc": "record a quality check", "log_material": "log material usage",
            "create_order": "create an order", "dispatch_order": "dispatch an order",
            "flag_incomplete": "see orders with missing steps", "check_stock": "check stock",
            "list_orders": "list orders",
        }
        guesses = [options[i] for i, p in r.ranking if i in options and p >= 0.15][:2]
        if guesses:
            msg = f"I'm not sure what you mean. Did you want to {' or '.join(guesses)}?"
        else:
            msg = "I'm not sure what you mean. I can check order status, mark stages done, record quality checks, log materials or create orders. Type 'help' for examples."
        if r.entities.get("order_id"):
            msg += f" (I noted order {r.entities['order_id']}.)"
        return self._reply(msg, r)

    def _reply(
        self, text: str, r: NLUResult, statuses: list[str] = None,
        context_used: bool = False, suggestions: list[str] = None,
    ) -> Reply:
        return Reply(text, r.intent, r.confidence, statuses or [], context_used, suggestions=suggestions or [])
