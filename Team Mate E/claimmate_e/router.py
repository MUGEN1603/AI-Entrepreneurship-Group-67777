"""Deterministic ClaimMate policy reference and simulated action ledger.

This module never calls a payment provider or visual model. ``model`` values in
the shipped examples are authored fixtures. Trusted order records and reviewer
identity must be supplied by an authenticated integration, not by a customer.
"""
from __future__ import annotations

import copy
from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
import threading
from datetime import datetime, timezone


POLICY_VERSION = "claimmate-policy-1.0"
MODEL_PINS = ("d1.2", "d1.2-fixture")
POLICY = {
    "version": POLICY_VERSION,
    "currency": "USD",
    "allowed_model_versions": list(MODEL_PINS),
    "max_order_total_cents": 4000,
    "min_has_photo": 0.95,
    "min_has_damage": 0.90,
    "min_matches_sku": 0.90,
    "min_shattered_confidence": 0.85,
    "max_review_signal": 0.15,
    "require_valid_damage_box": True,
    "auto_decline": False,
    "automatic_remedy": "refund",
}
SEVERITIES = {"shattered", "chipped", "box_only", "intact", "unclear"}
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _valid_id(value):
    return isinstance(value, str) and bool(ID_RE.fullmatch(value))


def _cents(value):
    return type(value) is int and value >= 0


def _probability(value):
    return type(value) in (float, int) and math.isfinite(value) and 0 <= value <= 1


def _json_safe_evidence(value):
    """Retain invalid-number evidence without emitting nonstandard JSON NaN."""
    if type(value) is float and not math.isfinite(value):
        return {"invalid_non_finite_number": str(value)}
    if isinstance(value, dict):
        return {key: _json_safe_evidence(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe_evidence(item) for item in value]
    return value


def route_case(case: dict) -> dict:
    """Return all failed gates; uncertainty always routes to human review.

    ``order`` is the current trusted lookup, not a financial memory note.
    Schema errors remain review outcomes and are also marked ``input_error``.
    """
    reasons = []
    gates = {}
    errors = []

    def gate(name, passed, code, error=False):
        gates[name] = bool(passed)
        if not passed:
            if code not in reasons:
                reasons.append(code)
            if error and code not in errors:
                errors.append(code)

    if not isinstance(case, dict):
        return {"actual_route": "review", "reasons": ["malformed_case"],
                "status": "input_error", "errors": ["malformed_case"],
                "gate_results": {}, "policy_version": POLICY_VERSION,
                "automatic_decline": False, "fixture_status": "unspecified"}
    for field in ("claim_id", "shop_id"):
        gate(field, _valid_id(case.get(field)), "invalid_" + field, True)
    gate("policy_version", case.get("policy_version", POLICY_VERSION) == POLICY_VERSION,
         "policy_version_mismatch", True)
    order = case.get("order")
    gate("order_present", isinstance(order, dict) and bool(order), "missing_order", True)
    if not isinstance(order, dict):
        order = {}
    for field in ("order_id", "line_id", "sku"):
        gate(field, _valid_id(order.get(field)), "invalid_" + field, True)
    gate("currency", order.get("currency") == "USD", "currency_not_usd")
    for field in ("paid", "delivered", "return_eligible"):
        gate(field, order.get(field) is True, field + "_not_confirmed")
    gate("single_line", type(order.get("line_count")) is int and order["line_count"] == 1,
         "not_single_line")
    gate("prior_remedy", order.get("prior_remedy") is False, "prior_remedy_or_unknown")
    gate("open_duplicate", order.get("open_duplicate") is False, "open_duplicate_or_unknown")
    for field in ("total_cents", "paid_cents", "remaining_refundable_cents"):
        gate(field + "_valid", _cents(order.get(field)), "invalid_" + field, True)
    requested = case.get("requested_amount_cents")
    gate("requested_amount_valid", _cents(requested) and requested > 0,
         "invalid_requested_amount_cents", True)
    total = order.get("total_cents")
    paid = order.get("paid_cents")
    remaining = order.get("remaining_refundable_cents")
    gate("order_value_cap", _cents(total) and total <= POLICY["max_order_total_cents"],
         "order_value_above_cap")
    gate("paid_balance_consistent", _cents(total) and _cents(paid) and paid > 0 and paid <= total,
         "inconsistent_paid_amount", True)
    gate("remaining_balance_consistent", _cents(paid) and _cents(remaining) and remaining <= paid,
         "inconsistent_remaining_balance", True)
    gate("within_remaining_balance", _cents(requested) and _cents(remaining)
         and requested > 0 and requested <= remaining, "refund_exceeds_remaining_balance")
    gate("requested_refund", case.get("requested_remedy") == "refund", "human_remedy_required")

    image = case.get("image")
    image = image if isinstance(image, dict) else {}
    gate("image_present", image.get("present") is True and isinstance(image.get("reference"), str)
         and bool(image.get("reference", "").strip()), "missing_photo")
    gate("image_decodable", image.get("decodable") is True, "undecodable_photo")
    gate("model_available", case.get("model_error") in (None, ""),
         "model_" + str(case.get("model_error") or "unavailable")[:80], True)
    model = case.get("model")
    gate("model_object", isinstance(model, dict), "malformed_model_output", True)
    model = model if isinstance(model, dict) else {}
    gate("model_version", isinstance(model.get("version"), str) and bool(model.get("version")),
         "missing_model_version", True)
    gate("model_version_pinned", model.get("version") in MODEL_PINS, "model_version_not_pinned", True)
    scores = model.get("scores")
    gate("scores_object", isinstance(scores, dict), "malformed_scores", True)
    scores = scores if isinstance(scores, dict) else {}
    for field, threshold in (("has_photo", POLICY["min_has_photo"]),
                             ("has_damage", POLICY["min_has_damage"]),
                             ("matches_sku", POLICY["min_matches_sku"])):
        value = scores.get(field)
        valid = _probability(value)
        gate(field + "_valid", valid, "invalid_" + field, True)
        gate(field + "_threshold", valid and value >= threshold, field + "_below_threshold")
    review_signal = scores.get("review_signal", scores.get("fraud_risk"))
    conflict = "review_signal" in scores and "fraud_risk" in scores and scores["review_signal"] != scores["fraud_risk"]
    gate("signal_alias_consistent", not conflict, "conflicting_signal_aliases", True)
    valid_signal = _probability(review_signal)
    gate("review_signal_valid", valid_signal, "invalid_review_signal", True)
    gate("review_signal_threshold", valid_signal and review_signal <= POLICY["max_review_signal"],
         "review_signal_above_threshold")
    severity = model.get("severity")
    severity = severity if isinstance(severity, dict) else {}
    gate("severity_label_valid", isinstance(severity.get("label"), str)
         and severity.get("label") in SEVERITIES, "invalid_severity_label", True)
    gate("severity_shattered", severity.get("label") == "shattered", "severity_not_shattered")
    severity_confidence = severity.get("confidence")
    gate("severity_confidence_valid", _probability(severity_confidence), "invalid_severity_confidence", True)
    gate("severity_confidence_threshold", _probability(severity_confidence)
         and severity_confidence >= POLICY["min_shattered_confidence"], "severity_confidence_below_threshold")
    box = model.get("damage_box")
    box = box if isinstance(box, dict) else {}
    coords = [box.get(x) for x in ("top", "bottom", "left", "right")]
    geometry = all(_probability(value) for value in coords)
    if geometry:
        top, bottom, left, right = coords
        geometry = top < bottom and left < right
    gate("damage_box_found", box.get("found") is True, "damage_box_not_found")
    gate("damage_box_confidence_valid", _probability(box.get("confidence")), "invalid_damage_box_confidence", True)
    gate("damage_box_geometry", geometry, "invalid_damage_box_geometry", True)
    return {
        "actual_route": "review" if reasons else "auto_approve",
        "reasons": reasons,
        "status": "input_error" if errors else "ok",
        "errors": errors,
        "gate_results": gates,
        "policy_version": POLICY_VERSION,
        "model_version": model.get("version"),
        "memory_version": case.get("memory_version", 1),
        "automatic_decline": False,
        "fixture_status": case.get("fixture_status", "unspecified"),
    }


class ActionSimulator:
    """Persistent, transactional replay ledger with no payment capabilities.

    Identity parameters must come from the trusted outer transport. This is a
    replay/integration test service, not an authorization server. Money state is
    a separate synthetic shop table and is re-read when an action is created.
    """
    REVIEW_ROLES = {"reviewer", "support_lead", "shop_owner"}

    def __init__(self, root=None, shop_id="demo-ceramics"):
        if not _valid_id(shop_id):
            raise ValueError("A valid trusted shop scope is required")
        self.shop_id = shop_id
        self.lock = threading.RLock()
        if root is None:
            db_path = ":memory:"
        else:
            root = Path(root)
            root.mkdir(parents=True, exist_ok=True)
            db_path = str(root / "replay_ledger.sqlite3")
        self.db = sqlite3.connect(db_path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS claims(claim_id TEXT PRIMARY KEY, shop_id TEXT NOT NULL,
              order_key TEXT, data TEXT NOT NULL, state TEXT NOT NULL, receipt TEXT);
            CREATE TABLE IF NOT EXISTS shop_orders(order_key TEXT PRIMARY KEY, data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS actions(action_key TEXT PRIMARY KEY, order_key TEXT UNIQUE,
              claim_id TEXT NOT NULL, state TEXT NOT NULL, data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,
              claim_id TEXT NOT NULL, trace_id TEXT NOT NULL, event TEXT NOT NULL, data TEXT NOT NULL);
        ''')

    @contextmanager
    def _transaction(self):
        # Acquire the database write reservation before any read-modify-write
        # checks. A per-instance Python lock cannot serialize another process.
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                yield
                self.db.commit()
            except BaseException:
                self.db.rollback()
                raise

    def _check_scope(self, row):
        if row["shop_id"] != self.shop_id:
            raise PermissionError("Claim is outside this simulator's trusted shop scope")

    @staticmethod
    def order_key(case):
        order = case.get("order") or {}
        return "|".join(str(x) for x in (case.get("shop_id"), order.get("order_id"), order.get("line_id")))

    def _event(self, claim_id, event, details):
        seq = self.db.execute("SELECT COALESCE(MAX(seq),0)+1 FROM events").fetchone()[0]
        trace_id = f"trace-sim-{seq:06d}"
        data = {"timestamp": now(), "event": event, "trace_id": trace_id,
                "claim_id": claim_id, "fixture_status": "synthetic_replay", **details}
        self.db.execute("INSERT INTO events(claim_id,trace_id,event,data) VALUES(?,?,?,?)",
                        (claim_id, trace_id, event, json.dumps(data, allow_nan=False)))
        return data

    def submit(self, case):
        if not isinstance(case, dict):
            raise ValueError("A claim object is required")
        case = _json_safe_evidence(copy.deepcopy(case))
        claim_id = case.get("claim_id")
        if not _valid_id(claim_id) or not _valid_id(case.get("shop_id")):
            raise ValueError("A valid claim_id and shop_id are required for ledger storage")
        if case["shop_id"] != self.shop_id:
            raise PermissionError("Claim is outside this simulator's trusted shop scope")
        with self._transaction():
            existing = self.db.execute("SELECT shop_id,order_key FROM claims WHERE claim_id=?", (claim_id,)).fetchone()
            if existing:
                self._check_scope(existing)
                if existing["order_key"] != self.order_key(case):
                    raise ValueError("A claim ID cannot be reused for a different order or line")
                self._event(claim_id, "duplicate_claim_read", {})
                return self.get(claim_id)
            order_key = self.order_key(case)
            original_route = route_case(case)
            # Only syntactically valid monetary records enter the synthetic source of truth.
            if isinstance(case.get("order"), dict) and not any(code.startswith("invalid_") or code.startswith("inconsistent_")
                    for code in original_route["errors"]):
                self.db.execute("INSERT OR IGNORE INTO shop_orders(order_key,data) VALUES(?,?)",
                                (order_key, json.dumps(case["order"], allow_nan=False)))
            current = self.db.execute("SELECT data FROM shop_orders WHERE order_key=?", (order_key,)).fetchone()
            if current:
                case["order"] = json.loads(current["data"])
            # An open or resolved claim on the same line cannot create another action.
            duplicate = self.db.execute("SELECT claim_id FROM claims WHERE order_key=?", (order_key,)).fetchone()
            if duplicate:
                case.setdefault("order", {})["open_duplicate"] = True
            routed = route_case(case)
            self.db.execute("INSERT INTO claims VALUES(?,?,?,?,?,NULL)",
                            (claim_id, case["shop_id"], order_key, json.dumps(case, allow_nan=False), "review"))
            self._event(claim_id, "claim_routed", {"route": routed})
            if routed["actual_route"] == "auto_approve":
                self._issue(claim_id, "refund", case["requested_amount_cents"], "auto_circuit", "All policy gates passed")
            return self.get(claim_id)

    def _issue(self, claim_id, remedy, amount_cents, actor, reason):
        claim = self.db.execute("SELECT * FROM claims WHERE claim_id=?", (claim_id,)).fetchone()
        order_key = claim["order_key"]
        previous = self.db.execute("SELECT * FROM actions WHERE order_key=?", (order_key,)).fetchone()
        if previous:
            self.db.execute("UPDATE claims SET state=?,receipt=? WHERE claim_id=?",
                            (previous["state"], previous["data"], claim_id))
            self._event(claim_id, "existing_action_reused", {"action_key": previous["action_key"]})
            return json.loads(previous["data"])
        current_row = self.db.execute("SELECT data FROM shop_orders WHERE order_key=?", (order_key,)).fetchone()
        if not current_row:
            raise ValueError("Current trusted order is unavailable")
        current = json.loads(current_row["data"])
        if any(current.get(flag) is not True for flag in ("paid", "delivered", "return_eligible")) \
                or current.get("prior_remedy") is not False or current.get("open_duplicate") is not False:
            raise ValueError("Action blocked by current order state")
        if current.get("currency") != "USD" or type(current.get("line_count")) is not int or current["line_count"] != 1:
            raise ValueError("Action requires a current single-line USD order")
        total, paid, remaining = (current.get(k) for k in ("total_cents", "paid_cents", "remaining_refundable_cents"))
        if not all(_cents(v) for v in (total, paid, remaining)) or not 0 < paid <= total or remaining > paid:
            raise ValueError("Action blocked by inconsistent current monetary facts")
        if remedy == "refund" and (not _cents(amount_cents) or amount_cents <= 0
                or not _cents(current.get("remaining_refundable_cents"))
                or amount_cents > current["remaining_refundable_cents"]):
            raise ValueError("Action blocked by current remaining balance")
        if remedy not in {"refund", "replacement"}:
            raise ValueError("Unsupported remedy")
        action_key = "sim-" + hashlib.sha256(order_key.encode()).hexdigest()[:24]
        stored_case = json.loads(claim["data"])
        state = "pending_reconciliation" if stored_case.get("simulate_action_timeout") else "completed"
        receipt = {"action_key": action_key, "receipt_id": "receipt-" + action_key,
                   "claim_id": claim_id, "shop_id": claim["shop_id"], "remedy": remedy,
                   "amount_cents": amount_cents if remedy == "refund" else 0,
                   "currency": current.get("currency"), "status": state,
                   "authorization_actor": actor, "reason": reason,
                   "simulated": True, "timestamp": now()}
        self.db.execute("INSERT INTO actions VALUES(?,?,?,?,?)",
                        (action_key, order_key, claim_id, state, json.dumps(receipt)))
        self.db.execute("UPDATE claims SET state=?,receipt=? WHERE claim_id=?", (state, json.dumps(receipt), claim_id))
        if state == "completed":
            self._finish_order(order_key, current, receipt)
        self._event(claim_id, "action_" + state, receipt)
        return receipt

    def _finish_order(self, order_key, current, receipt):
        current["prior_remedy"] = True
        if receipt["remedy"] == "refund":
            current["remaining_refundable_cents"] -= receipt["amount_cents"]
        self.db.execute("UPDATE shop_orders SET data=? WHERE order_key=?", (json.dumps(current), order_key))

    def review(self, claim_id, decision, actor_id, role, reason, amount_cents=None):
        if role not in self.REVIEW_ROLES or not _valid_id(actor_id):
            raise PermissionError("Only an authenticated reviewer may resolve a claim")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("A reviewer reason is required")
        if decision not in {"refund", "replacement", "decline", "request_evidence"}:
            raise ValueError("Unsupported reviewer decision")
        blocked = None
        with self._transaction():
            row = self.db.execute("SELECT * FROM claims WHERE claim_id=?", (claim_id,)).fetchone()
            if row is None:
                raise KeyError(claim_id)
            self._check_scope(row)
            if row["state"] in {"completed", "declined", "pending_reconciliation"}:
                self._event(claim_id, "repeat_human_decision_ignored", {"actor": actor_id, "reason": reason})
                return self.get(claim_id)
            self._event(claim_id, "human_decision", {"actor": actor_id, "role": role, "decision": decision, "reason": reason})
            if decision in {"decline", "request_evidence"}:
                state = "declined" if decision == "decline" else "awaiting_evidence"
                self.db.execute("UPDATE claims SET state=? WHERE claim_id=?", (state, claim_id))
            else:
                case = json.loads(row["data"])
                try:
                    self._issue(claim_id, decision,
                                case.get("requested_amount_cents") if amount_cents is None else amount_cents,
                                actor_id, reason)
                except ValueError as exc:
                    # Preserve the failed attempt while keeping the case open.
                    blocked = exc
                    self._event(claim_id, "action_blocked", {"actor": actor_id, "decision": decision, "reason": str(exc)})
            result = self.get(claim_id)
        if blocked:
            raise blocked
        return result

    def reconcile(self, action_key):
        """Resolve an uncertain simulated provider outcome by its original key."""
        blocked = None
        with self._transaction():
            action = self.db.execute("SELECT * FROM actions WHERE action_key=?", (action_key,)).fetchone()
            if action is None:
                raise KeyError(action_key)
            self.get(action["claim_id"])  # Enforce the bound shop before reconciliation.
            receipt = json.loads(action["data"])
            if action["state"] == "completed":
                return receipt
            current = json.loads(self.db.execute("SELECT data FROM shop_orders WHERE order_key=?",
                                                 (action["order_key"],)).fetchone()["data"])
            remaining = current.get("remaining_refundable_cents")
            if current.get("prior_remedy") is not False or current.get("currency") != receipt["currency"] \
                    or not _cents(remaining) or (receipt["remedy"] == "refund" and remaining < receipt["amount_cents"]):
                blocked = ValueError("Current order conflicts with the pending action; keep pending and investigate by the same key")
                self._event(action["claim_id"], "reconciliation_blocked", {"action_key": action_key, "reason": str(blocked)})
            else:
                receipt["status"] = "completed"
                receipt["reconciled_at"] = now()
                self._finish_order(action["order_key"], current, receipt)
                self.db.execute("UPDATE actions SET state='completed',data=? WHERE action_key=?", (json.dumps(receipt), action_key))
                self.db.execute("UPDATE claims SET state='completed',receipt=? WHERE claim_id=?", (json.dumps(receipt), action["claim_id"]))
                self._event(action["claim_id"], "action_reconciled", {"action_key": action_key})
        if blocked:
            raise blocked
        return receipt

    def set_current_order(self, claim_id, updates):
        """Test adapter for a fresh read-only shop lookup response; not an agent tool."""
        with self._transaction():
            row = self.db.execute("SELECT order_key,shop_id FROM claims WHERE claim_id=?", (claim_id,)).fetchone()
            if not row:
                raise KeyError(claim_id)
            self._check_scope(row)
            current = json.loads(self.db.execute("SELECT data FROM shop_orders WHERE order_key=?", (row["order_key"],)).fetchone()["data"])
            current.update(updates)
            self.db.execute("UPDATE shop_orders SET data=? WHERE order_key=?", (json.dumps(current, allow_nan=False), row["order_key"]))

    def get(self, claim_id):
        with self.lock:
            row = self.db.execute("SELECT * FROM claims WHERE claim_id=?", (claim_id,)).fetchone()
            if row is None:
                raise KeyError(claim_id)
            self._check_scope(row)
            case = json.loads(row["data"])
            events = [json.loads(x["data"]) for x in self.db.execute("SELECT data FROM events WHERE claim_id=? ORDER BY seq", (claim_id,))]
            completed = self.db.execute("SELECT COUNT(*) FROM actions WHERE claim_id=? AND state='completed'", (claim_id,)).fetchone()[0]
            return {"claim_id": claim_id, "shop_id": row["shop_id"], "state": row["state"],
                    "case": case, "route": route_case(case), "receipt": json.loads(row["receipt"]) if row["receipt"] else None,
                    "events": events, "action_count": completed, "simulated": True}

    def snapshot(self):
        with self.lock:
            return {"claims": [self.get(row[0]) for row in self.db.execute("SELECT claim_id FROM claims WHERE shop_id=? ORDER BY claim_id", (self.shop_id,))],
                    "completed_actions": self.db.execute("SELECT COUNT(*) FROM actions a JOIN claims c ON a.claim_id=c.claim_id WHERE a.state='completed' AND c.shop_id=?", (self.shop_id,)).fetchone()[0],
                    "pending_actions": self.db.execute("SELECT COUNT(*) FROM actions a JOIN claims c ON a.claim_id=c.claim_id WHERE a.state='pending_reconciliation' AND c.shop_id=?", (self.shop_id,)).fetchone()[0],
                    "simulated": True}

    def close(self):
        self.db.close()
