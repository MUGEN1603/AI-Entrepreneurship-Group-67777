"""Offline integration rehearsal. All external responses and identities are fixtures."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


def new_id():
    return str(uuid4())


def rehearse(config, scenario):
    case = config["demo_cases"][scenario]
    claim_id = case["claim_id"]
    reviewer_allowlist = config.get("fixture_review", {}).get("reviewer_allowlist", [])
    ledger = {"status": "new", "receipt_id": None}
    events = []
    channel = {"slack_channel_id": "DEMO-CHANNEL", "slack_team_id": "DEMO-TEAM",
               "slack_root_ts": "1795600000.000001"}
    metadata = {"claim_id": claim_id, "shop_id": config["shop_id"],
                "model_mode": "fixture", "action_mode": "simulated",
                "policy_version": config["policy_version"],
                "memory_version": config["memory_version"]}

    def log(trace_id, stage, **fields):
        events.append(dict(metadata, seq=len(events) + 1, stage=stage,
                           recorded_at_utc=datetime.now(timezone.utc).isoformat(),
                           trace_id=trace_id, run_id=new_id(), **fields))

    def issue_once(trace, remedy, actor):
        if ledger["receipt_id"]:
            log(trace, "action.duplicate_ignored", receipt_id=ledger["receipt_id"])
            return
        ledger.update(status="closed", receipt_id="SIM-" + claim_id + "-01")
        log(trace, "action.completed", remedy=remedy, actor=actor,
            receipt_id=ledger["receipt_id"], status=ledger["status"])

    def reviewer_click(actor, decision):
        trace = new_id()
        if actor not in reviewer_allowlist:
            log(trace, "review.unauthorized", actor=actor, **channel)
            return
        if ledger["status"] == "closed":
            log(trace, "review.duplicate_ignored", actor=actor,
                receipt_id=ledger["receipt_id"], **channel)
            return
        if ledger["status"] != "pending_review":
            raise RuntimeError("A reviewer decision requires an open review")
        log(trace, "review.recorded", actor=actor, decision=decision,
            reason="Rim damage affects use", **channel)
        issue_once(trace, decision, actor)

    trace = new_id()
    log(trace, "intake.received", order_id=case["order_id"], **channel)
    log(trace, "order.loaded", sku=case["sku"], amount_usd_cents=case["amount_usd_cents"])
    # These previously specified answers rehearse the integration contract.
    # Member B owns visual inference and the deterministic router.
    if scenario == "chipped":
        scores = dict(has_photo=.99, has_damage=.88, matches_sku=.95,
                      severity="chipped", severity_probability=.68, review_signal=.02)
        route, reasons = "human_review", [
            "refund_not_requested",
            "damage_below_min",
            "severity_not_shattered",
            "severity_probability_below_min",
        ]
    else:
        scores = dict(has_photo=.99, has_damage=.96, matches_sku=.93,
                      severity="shattered", severity_probability=.91, review_signal=.03)
        route, reasons = "auto_refund", ["all_gates_pass"]
    log(trace, "model.checked", model=config["agents"]["triage"]["model"],
        scores=scores, photo_ref=case["photo_ref"], box_found=True)
    log(trace, "route.selected", route=route, reasons=reasons, router_mode="fixture")
    if route == "human_review":
        ledger["status"] = "pending_review"
        log(trace, "slack.review_requested", status=ledger["status"], **channel)
        reviewer_click("DEMO-OBSERVER", "replace")
        reviewer_click("DEMO-REVIEWER", "replace")
        reviewer_click("DEMO-REVIEWER", "replace")
    else:
        issue_once(trace, "refund", "guarded_simulator")
    log(new_id(), "intake.replayed", status=ledger["status"], receipt_id=ledger["receipt_id"])
    log(new_id(), "curator.read", trigger="manual_replay", source_claim_ids=[claim_id],
        source_trace_ids=[row["trace_id"] for row in events if row["stage"] == "action.completed"])
    return events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=["chipped", "clear"], default="chipped", nargs="?")
    parser.add_argument("--jsonl", action="store_true", help="Print one JSON object per event")
    args = parser.parse_args()
    config = json.loads(Path(__file__).with_name("config.json").read_text(encoding="utf-8"))
    events = rehearse(config, args.scenario)
    for event in events:
        if args.jsonl:
            print(json.dumps(event, ensure_ascii=False))
        else:
            detail = (event.get("route") or event.get("decision") or event.get("receipt_id")
                      or event.get("status") or event.get("sku") or "")
            print(f"{event['seq']:>2}  {event['claim_id']}  {event['stage']:<25} {detail}")
    if not args.jsonl:
        print("Offline fixtures. The ledger lasts for this run. Use --jsonl for full IDs and fields.")


if __name__ == "__main__":
    main()
