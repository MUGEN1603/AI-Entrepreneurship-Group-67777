"""triage_claim: the guarded service the Triage agent calls (Member B).

op "triage"          shop_order_lookup -> liquid_d1_system1 (only with a usable
                     photo) -> claims_v1 router -> action service or review card.
op "review_decision" reads the reviewer's thread reply. Identity is Slack's
                     verified user ID on the event, checked against the
                     allowlist in config.json, never a typed name.

Agents never call issue_refund_or_replacement. Only this service does, with an
authorization that is either the router's trace or a verified review event.
In-memory ledger and simulated receipts: this is a reference implementation for
Member C's endpoint, not a production service.
"""

from __future__ import annotations

from claims_v1 import POLICY_VERSION, case_key, route_claim

REVIEW_ACTIONS = ("refund", "replacement", "request_evidence", "decline")


def issue_refund_or_replacement(ledger: dict, key: str, claim_id: str, remedy: str,
                                amount_cents: int, authorization: str) -> dict:
    """Simulated action service. Idempotent on the case key."""
    if key in ledger and ledger[key]["status"] == "completed":
        return ledger[key]
    if not (authorization.startswith(f"router:{POLICY_VERSION}:")
            or authorization.startswith("human:")):
        return {"status": "rejected", "reason": "unauthorized"}
    rec = {"status": "completed", "remedy": remedy, "amount_cents": amount_cents,
           "receipt_id": f"SIM-{claim_id}-01", "authorization": authorization,
           "mode": "simulated"}
    ledger[key] = rec
    return rec


def triage(claim: dict, shop: dict, d1_answers: dict | None, ledger: dict,
           trace_id: str) -> dict:
    order = shop.get((claim["order_id"], claim["line_id"]))
    d1 = d1_answers if claim.get("photo_status") == "ok" else None
    tr = route_claim(claim, order, d1, ledger, trace_id)
    out = {"claim_id": claim["claim_id"], "trace_id": trace_id, "route": tr["route"],
           "reasons": tr["reasons"], "policy_version": tr["policy_version"],
           "memory_version": tr["memory_version"]}
    if tr["route"] == "auto_refund":
        a = tr["action"]
        rec = issue_refund_or_replacement(ledger, a["case_key"], claim["claim_id"],
                                          "refund", a["amount_cents"], a["authorization"])
        out["receipt_id"] = rec.get("receipt_id")
    elif tr["route"] == "human_review":
        ledger[tr["action"]["case_key"]] = {"status": "pending_review",
                                            "reasons": tr["reasons"],
                                            "amount_cents": order and order["line_paid_cents"]}
    else:
        out["receipt_id"] = tr["action"].get("receipt_id")
    out["trace"] = tr
    return out


def review_decision(event: dict, allowlist: list[str], ledger: dict) -> dict:
    """event: {shop_id, claim_id, slack_user_id, event_ts, text} from Slack.
    The text starts with the action, then the reason: "Replacement. Rim chip affects use." """
    key = case_key(event["shop_id"], event["claim_id"])
    case = ledger.get(key)
    if event["slack_user_id"] not in allowlist:
        return {"result": "review.unauthorized", "changed": False}
    if case is None:
        return {"result": "review.unknown_case", "changed": False}
    if case["status"] == "completed" or case["status"] == "declined":
        return {"result": "review.duplicate_ignored", "changed": False,
                "receipt_id": case.get("receipt_id")}
    head, _, reason = event["text"].partition(".")
    action = head.strip().lower()
    reason = reason.strip()
    if action not in REVIEW_ACTIONS:
        return {"result": "review.unparsed", "changed": False}
    if not reason:
        return {"result": "review.reason_required", "changed": False}
    auth = f"human:{event['slack_user_id']}:{event['event_ts']}"
    if action == "request_evidence":
        case.update(status="pending_review", last_request=reason)
        return {"result": "review.evidence_requested", "changed": True}
    if action == "decline":
        ledger[key] = {"status": "declined", "reason": reason, "authorization": auth}
        return {"result": "review.declined", "changed": True}
    rec = issue_refund_or_replacement(ledger, key, event["claim_id"], action,
                                      case.get("amount_cents") or 0, auth)
    rec["reason"] = reason
    return {"result": f"review.{action}", "changed": True, "receipt_id": rec["receipt_id"]}
