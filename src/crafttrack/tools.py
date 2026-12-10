"""Backend actions / tools (Member 3).

Every state-changing action goes through this module and returns an ActionResult with an
explicit ActionStatus, which is also written to action_log. The dialogue layer renders the
status verbatim, so the assistant can never claim success for something that failed,
was only simulated, or is still waiting for approval.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum

from . import config, db, rules


class ActionStatus(str, Enum):
    SUCCESS = "SUCCESS"                    # really executed against the database
    SIMULATED = "SIMULATED"                # external effect only simulated (no real integration)
    FAILED = "FAILED"                      # not executed: rule violation, bad input or tool error
    PENDING_APPROVAL = "PENDING_APPROVAL"  # recorded, waiting for an explicit approval step


@dataclass
class ActionResult:
    action: str
    status: ActionStatus
    message: str
    reasons: list[str] = field(default_factory=list)
    data: dict = field(default_factory=dict)


class ToolUnavailableError(RuntimeError):
    pass


class Tools:
    def __init__(self, conn, session_id: str = "default"):
        self.conn = conn
        self.session_id = session_id

    # ----------------------------------------------------------- helpers
    def _finish(self, result: ActionResult, params: dict) -> ActionResult:
        msg = result.message + (" | " + " ".join(result.reasons) if result.reasons else "")
        db.log_action(self.conn, self.session_id, result.action, params, result.status.value, msg)
        return result

    def _sync_status(self, order_id: str) -> str:
        new = rules.derive_status(self.conn, order_id)
        db.set_order_status(self.conn, order_id, new)
        return new

    # ----------------------------------------------------------- actions
    def create_order(self, craft_code: str, quantity: int, due: date, customer_ref: str = "WALK-IN") -> ActionResult:
        params = {"craft": craft_code, "quantity": quantity, "due": due, "customer_ref": customer_ref}
        check = rules.validate_new_order(self.conn, craft_code, quantity, due)
        if not check.ok:
            return self._finish(ActionResult("create_order", ActionStatus.FAILED, "Order not created.", check.reasons), params)
        try:
            oid = db.insert_order(self.conn, customer_ref, craft_code, quantity, due.isoformat())
        except Exception as exc:  # DB constraint or IO error -> never report success
            return self._finish(ActionResult("create_order", ActionStatus.FAILED, "Order not created.", [f"Database error: {exc}"]), params)
        p = rules.order_progress(self.conn, oid)
        return self._finish(
            ActionResult("create_order", ActionStatus.SUCCESS, f"Created {oid}.", data={"order_id": oid, "progress": p}),
            params,
        )

    def complete_stage(self, order_id: str, seq: int) -> ActionResult:
        params = {"order_id": order_id, "seq": seq}
        check = rules.check_complete_stage(self.conn, order_id, seq)
        if not check.ok:
            return self._finish(ActionResult("complete_stage", ActionStatus.FAILED, "Stage not marked done.", check.reasons), params)
        db.mark_stage_done(self.conn, order_id, seq)
        status = self._sync_status(order_id)
        p = rules.order_progress(self.conn, order_id)
        stage = check.data["stage"]
        return self._finish(
            ActionResult(
                "complete_stage", ActionStatus.SUCCESS,
                f"Marked '{stage['stage']}' done for {order_id}.",
                data={"stage": stage, "progress": p, "order_status": status},
            ),
            params,
        )

    def record_qc(self, order_id: str, seq: int, result: str, notes: str = "") -> ActionResult:
        params = {"order_id": order_id, "seq": seq, "result": result, "notes": notes}
        if result not in ("pass", "fail"):
            return self._finish(ActionResult("record_qc", ActionStatus.FAILED, "QC not recorded.", ["Result must be pass or fail."]), params)
        check = rules.check_qc(self.conn, order_id, seq)
        if not check.ok:
            return self._finish(ActionResult("record_qc", ActionStatus.FAILED, "QC not recorded.", check.reasons), params)
        stage = check.data["stage"]
        db.insert_qc(self.conn, order_id, seq, stage["checkpoint"], result, notes)
        status = self._sync_status(order_id)
        return self._finish(
            ActionResult(
                "record_qc", ActionStatus.SUCCESS,
                f"Recorded {result.upper()} for '{stage['checkpoint']}' on {order_id}.",
                data={"stage": stage, "order_status": status, "progress": rules.order_progress(self.conn, order_id)},
            ),
            params,
        )

    def log_material(self, order_id: str, material: str, qty: float) -> ActionResult:
        params = {"order_id": order_id, "material": material, "qty": qty}
        check = rules.check_material(self.conn, order_id, material, qty)
        if not check.ok:
            return self._finish(ActionResult("log_material", ActionStatus.FAILED, "Material usage not logged.", check.reasons), params)
        try:
            db.record_material_usage(self.conn, order_id, material, qty)
        except Exception as exc:
            return self._finish(ActionResult("log_material", ActionStatus.FAILED, "Material usage not logged.", [f"Database error: {exc}"]), params)
        mat = db.get_material(self.conn, material)
        warn = mat["stock"] <= mat["reorder_level"]
        return self._finish(
            ActionResult(
                "log_material", ActionStatus.SUCCESS,
                f"Logged {qty:g} {mat['unit']} of {material} on {order_id}.",
                data={"remaining": mat["stock"], "unit": mat["unit"], "low_stock": warn},
            ),
            params,
        )

    def request_dispatch(self, order_id: str) -> ActionResult:
        """Step 1 of dispatch: validate and park the order awaiting supervisor approval."""
        params = {"order_id": order_id}
        check = rules.check_dispatch(self.conn, order_id)
        if not check.ok:
            return self._finish(ActionResult("request_dispatch", ActionStatus.FAILED, f"{order_id} cannot be dispatched.", check.reasons), params)
        db.set_order_status(self.conn, order_id, "pending_dispatch_approval")
        return self._finish(
            ActionResult("request_dispatch", ActionStatus.PENDING_APPROVAL, f"{order_id} passed all checks and is awaiting supervisor approval for dispatch."),
            params,
        )

    def approve_dispatch(self, order_id: str) -> ActionResult:
        """Step 2: approval -> book courier. The courier is a simulation in Phase I."""
        params = {"order_id": order_id}
        order = db.get_order(self.conn, order_id)
        if order is None or order["status"] != "pending_dispatch_approval":
            return self._finish(ActionResult("approve_dispatch", ActionStatus.FAILED, "Nothing to approve.", [f"{order_id} is not awaiting dispatch approval."]), params)
        try:
            booking = self._courier_book(order_id)
        except ToolUnavailableError as exc:
            # roll back to ready state so the user can retry later; never claim dispatch
            db.set_order_status(self.conn, order_id, "ready_for_dispatch")
            return self._finish(
                ActionResult("approve_dispatch", ActionStatus.FAILED, f"Dispatch of {order_id} was NOT completed.", [str(exc), "Order returned to 'ready_for_dispatch'; you can retry later."]),
                params,
            )
        db.set_order_status(self.conn, order_id, "dispatched_simulated")
        return self._finish(
            ActionResult("approve_dispatch", ActionStatus.SIMULATED, f"Dispatch of {order_id} simulated. Courier booking ref {booking} (no real shipment was created).", data={"booking": booking}),
            params,
        )

    def reject_dispatch(self, order_id: str) -> ActionResult:
        params = {"order_id": order_id}
        order = db.get_order(self.conn, order_id)
        if order is None or order["status"] != "pending_dispatch_approval":
            return self._finish(ActionResult("reject_dispatch", ActionStatus.FAILED, "Nothing to reject.", [f"{order_id} is not awaiting approval."]), params)
        db.set_order_status(self.conn, order_id, "ready_for_dispatch")
        return self._finish(ActionResult("reject_dispatch", ActionStatus.SUCCESS, f"Dispatch request for {order_id} withdrawn; order is back to 'ready_for_dispatch'."), params)

    # ----------------------------------------------------------- simulated external tool
    def _courier_book(self, order_id: str) -> str:
        if "courier" in config.outages():
            raise ToolUnavailableError("Courier booking service is unavailable (simulated outage).")
        return f"SIM-CR-{order_id[-4:]}"
