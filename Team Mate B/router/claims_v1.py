"""ClaimMate deterministic claim router, policy claims-v1 (Member B).

The model makes narrow judgments; this code makes the decision.
Nothing here reads the customer's free text or parses model prose.

Shared team values (AGENTS.md section 0): shop ceramics-demo, USD in integer
cents, cap 4000 cents inclusive, policy claims-v1, memory sku-v1, model d1.2,
case key = shop_id + claim_id (also the idempotency key for actions).

Routes
  auto_refund               every gate passes -> one simulated refund
  human_review              anything else     -> review card, every failed reason kept
  return_existing_receipt   this case already has a receipt
  return_current_state      this case is pending or waiting for review

Invariant: there is no decline route. Only an authorized human may decline.
"""

from __future__ import annotations

from dataclasses import dataclass, field

POLICY_VERSION = "claims-v1"
MEMORY_VERSION = "sku-v1"
MODEL_PIN = "d1.2"          # thresholds below are only valid for this model
SHOP_ID = "ceramics-demo"

THRESHOLDS = {
    "has_photo_min": 0.95,
    "has_damage_min": 0.90,
    "matches_sku_min": 0.90,
    "severity_label": "shattered",
    "severity_prob_min": 0.85,
    "review_signal_max": 0.15,
    "order_total_max_cents": 4000,   # $40.00 passes, $40.01 goes to review
    "currency": "USD",
}

SEVERITY_LABELS = ("shattered", "chipped", "box_only", "intact", "unclear")
REQUIRED_QUESTIONS = ("has_photo", "has_damage", "matches_sku", "severity",
                      "damage_box", "review_signal")

# Reason codes, named like Member C's replay (integration/replay.py).
REASON = {
    "currency": "currency_not_usd",
    "delivered": "order_not_delivered",
    "paid": "order_not_paid",
    "eligible": "order_not_eligible",
    "single_line": "order_not_single_line",
    "order_total": "order_total_above_cap",
    "balance": "refund_above_balance",
    "no_prior_remedy": "prior_remedy_exists",
    "no_open_duplicate": "open_duplicate_claim",
    "refund_requested": "refund_not_requested",
    "model_version": "model_version_not_pinned",
    "has_photo": "photo_below_min",
    "has_damage": "damage_below_min",
    "matches_sku": "sku_match_below_min",
    "severity_label": "severity_not_shattered",
    "severity_prob": "severity_probability_below_min",
    "review_signal": "review_signal_above_max",
}


def case_key(shop_id: str, claim_id: str) -> str:
    """Case key and idempotency key: one action per claim (AGENTS.md rule 4)."""
    return f"{shop_id}:{claim_id}"


@dataclass
class Gate:
    id: str
    value: object
    op: str
    threshold: object
    passed: bool

    def as_dict(self):
        return {"id": self.id, "value": self.value, "op": self.op,
                "threshold": self.threshold, "pass": self.passed}


@dataclass
class Trace:
    claim_id: str
    trace_id: str
    model_version: str | None = None
    gates: list = field(default_factory=list)
    reasons: list = field(default_factory=list)
    route: str = "human_review"
    action: dict | None = None

    def gate(self, gid, value, op, threshold):
        if value is None:
            ok = False
        elif op == ">=":
            ok = value >= threshold
        elif op == "<=":
            ok = value <= threshold
        elif op == "==":
            ok = value == threshold
        else:
            raise ValueError(op)
        self.gates.append(Gate(gid, value, op, threshold, ok))
        if not ok:
            self.reasons.append(REASON[gid])
        return ok

    def as_dict(self):
        return {"trace_id": self.trace_id, "claim_id": self.claim_id,
                "policy_version": POLICY_VERSION, "memory_version": MEMORY_VERSION,
                "model_version": self.model_version, "route": self.route,
                "reasons": self.reasons, "gates": [g.as_dict() for g in self.gates],
                "action": self.action}


# ---------------------------------------------------------------- validation

def check_box(ans) -> tuple[bool, str]:
    """d1 box answer: {box: {top,bottom,left,right}, confidence}; edges are
    fractions 0-1 from the top-left. 'Not found' is valid model behaviour but
    fails the gate."""
    if not isinstance(ans, dict):
        return False, "damage_box_missing"
    if ans.get("found") is False or ans.get("box") is None:
        return False, "damage_box_not_found"
    b = ans["box"]
    try:
        t, bo, l, r = (float(b[k]) for k in ("top", "bottom", "left", "right"))
    except (KeyError, TypeError, ValueError):
        return False, "damage_box_malformed"
    if not all(0.0 <= v <= 1.0 for v in (t, bo, l, r)):
        return False, "damage_box_out_of_bounds"
    if not (t < bo and l < r):
        return False, "damage_box_empty"
    return True, "ok"


def validate_d1(d1) -> tuple[dict | None, str | None]:
    """(answers, None) if every required answer is well typed, else (None, reason)."""
    if d1 is None:
        return None, "model_no_response"
    if "error" in d1:
        return None, f"model_error_{d1['error'].get('code', 'unknown')}"
    a = d1.get("answers")
    if not isinstance(a, dict):
        return None, "model_output_malformed"
    for q in REQUIRED_QUESTIONS:
        if q not in a:
            return None, f"model_output_missing_{q}"
    for q in ("has_photo", "has_damage", "matches_sku", "review_signal"):
        v = a[q].get("noul") if isinstance(a[q], dict) else None
        if not isinstance(v, (int, float)) or not 0.0 <= v <= 1.0:
            return None, f"model_output_malformed_{q}"
    probs = a["severity"].get("probabilities") if isinstance(a["severity"], dict) else None
    if (not isinstance(probs, dict) or set(probs) != set(SEVERITY_LABELS)
            or abs(sum(probs.values()) - 1.0) > 0.02):
        return None, "model_output_malformed_severity"
    return a, None


# -------------------------------------------------------------------- router

def route_claim(claim: dict, order: dict | None, d1: dict | None,
                ledger: dict, trace_id: str) -> dict:
    T = THRESHOLDS
    tr = Trace(claim_id=claim["claim_id"], trace_id=trace_id)
    key = case_key(claim["shop_id"], claim["claim_id"])

    # 0. One action per claim: a repeat never issues a second action.
    prior = ledger.get(key)
    if prior:
        tr.reasons.append(f"repeat_{prior['status']}")
        tr.route = ("return_existing_receipt" if prior["status"] == "completed"
                    else "return_current_state")
        tr.action = {"case_key": key, **prior}
        return tr.as_dict()

    # 1. Trusted shop facts, re-read now. Never the photo, never the text.
    if order is None:
        tr.reasons.append("order_not_found")
    else:
        tr.gate("currency", order.get("currency"), "==", T["currency"])
        tr.gate("delivered", order.get("delivered"), "==", True)
        tr.gate("paid", order.get("paid"), "==", True)
        tr.gate("eligible", order.get("eligible"), "==", True)
        tr.gate("single_line", order.get("line_count"), "==", 1)
        tr.gate("order_total", order.get("order_total_cents"), "<=",
                T["order_total_max_cents"])
        tr.gate("balance", order.get("line_paid_cents"), "<=",
                order.get("remaining_refundable_cents", -1))
        if order.get("prior_remedy") == "unknown":
            tr.reasons.append("prior_remedy_uncertain")
        else:
            tr.gate("no_prior_remedy", order.get("prior_remedy"), "==", "none")
        tr.gate("no_open_duplicate", order.get("open_claims_on_line", 0), "==", 0)
    tr.gate("refund_requested", claim.get("requested_remedy"), "==", "refund")

    # 2. Photo screen before inference: no usable photo, no model call.
    if claim.get("photo_status") != "ok":
        tr.reasons.append(f"photo_{claim.get('photo_status') or 'missing'}")
    else:
        answers, err = validate_d1(d1)
        if err:
            tr.reasons.append(err)
        else:
            tr.model_version = d1.get("model")
            tr.gate("model_version", tr.model_version, "==", MODEL_PIN)
            tr.gate("has_photo", answers["has_photo"]["noul"], ">=", T["has_photo_min"])
            tr.gate("has_damage", answers["has_damage"]["noul"], ">=", T["has_damage_min"])
            tr.gate("matches_sku", answers["matches_sku"]["noul"], ">=", T["matches_sku_min"])
            probs = answers["severity"]["probabilities"]
            tr.gate("severity_label", max(probs, key=probs.get), "==", T["severity_label"])
            tr.gate("severity_prob", probs.get(T["severity_label"]), ">=", T["severity_prob_min"])
            tr.gate("review_signal", answers["review_signal"]["noul"], "<=", T["review_signal_max"])
            ok, why = check_box(answers["damage_box"])
            tr.gates.append(Gate("damage_box", why, "==", "ok", ok))
            if not ok:
                tr.reasons.append(why)

    # 3. Decide. Every gate passes and no reasons -> one refund. Else review.
    if not tr.reasons and all(g.passed for g in tr.gates):
        tr.route = "auto_refund"
        tr.action = {"case_key": key, "operation": "issue_refund_or_replacement",
                     "remedy": "refund", "amount_cents": order["line_paid_cents"],
                     "authorization": f"router:{POLICY_VERSION}:{trace_id}"}
    else:
        tr.route = "human_review"
        tr.action = {"case_key": key, "operation": "slack_post_review_card",
                     "allowed_actions": ["refund", "replacement",
                                         "request_evidence", "decline"]}
    return tr.as_dict()
