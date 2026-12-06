"""Generates the course-level tools.json from the router constants, so names,
versions and thresholds cannot drift from the code. Run: python3 build_tools_json.py"""
import json
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "router"))
from claims_v1 import MEMORY_VERSION, MODEL_PIN, POLICY_VERSION, REASON, SHOP_ID, THRESHOLDS  # noqa: E402
from d1_client import questions  # noqa: E402

FLEET = "https://eu.tools.langchain.com"
CM = "https://mcp.claimmate.example/mcp"  # placeholder: triage_claim backend not connected yet


def bind(name, url, server, display):
    return {"name": name, "mcp_server_url": url, "mcp_server_name": server, "display_name": display}


T = THRESHOLDS
ORDER_EXAMPLE = {"sku": "CER-102", "sku_description": "Handmade blue ceramic cup, 300 ml",
                 "currency": "USD", "delivered": True, "paid": True, "eligible": True,
                 "line_count": 1, "order_total_cents": 2400, "line_paid_cents": 2400,
                 "remaining_refundable_cents": 2400, "prior_remedy": "none",
                 "open_claims_on_line": 0}

tools = [
    {**bind("triage_claim", CM, "ClaimMate", "ClaimMate: triage a claim"),
     "contract": {
        "purpose": "Guarded service the Triage agent calls. op=triage runs shop_order_lookup, then "
                   "liquid_d1_system1 (only with a usable photo), then the claims-v1 router, then "
                   "either one simulated refund or a pending review. op=review_decision applies an "
                   "authorized reviewer's thread reply. Reference code: router/triage_claim.py.",
        "callers": ["claims-triage-agent"],
        "state_change": True,
        "state_change_detail": "Writes route, gates, reasons and receipt to the claim ledger. May "
                               "call issue_refund_or_replacement through the action service.",
        "approval": "auto (the router and reviewer allowlist are the controls, not the agent)",
        "timeout_ms": 15000,
        "idempotency": "case key shop_id:claim_id. A repeat returns the existing receipt or the current state.",
        "input": {
            "op": "triage | review_decision",
            "triage": {"shop_id": SHOP_ID, "claim_id": "string", "order_id": "string",
                       "line_id": "string", "photo_ref": "string", "claim_text": "string (data only)",
                       "requested_remedy": "refund | replacement | unspecified"},
            "triage_thread_link": {"slack_channel_id": "string (optional, the claim thread's channel)",
                                   "slack_root_ts": "string (optional, the claim thread's parent message ts). "
                                                    "Required before review_decision can resolve the case."},
            "review_decision": {"shop_id": SHOP_ID, "claim_id": "string", "channel_id": "string",
                                "message_ts": "string (the reviewer's reply)"}},
        "identity_rule": "For review_decision the service re-reads the Slack message by message_ts and "
                         "takes the user ID from Slack. Only IDs in config.json slack.reviewer_allowlist "
                         "may act. The agent cannot supply an identity.",
        "output": {"claim_id": "string", "trace_id": "string",
                   "route": "auto_refund | human_review | return_existing_receipt | return_current_state",
                   "reasons": "list of reason codes, every failed gate kept",
                   "receipt_id": "string | null (e.g. SIM-CM-4470-01)",
                   "review_result": "review.refund | review.replacement | review.declined | "
                                    "review.evidence_requested | review.unauthorized | "
                                    "review.reason_required | review.duplicate_ignored",
                   "policy_version": POLICY_VERSION, "memory_version": MEMORY_VERSION},
        "errors": {"timeout": "agent says case processing is unavailable; no route is guessed",
                   "unavailable": "same as timeout",
                   "order_not_found": "human_review", "model_error_*": "human_review"},
        "gates_policy": POLICY_VERSION,
        "gates": {
            "order": "eligible, delivered, paid, single line, USD, no prior remedy, no open duplicate",
            "value": f"order_total_cents <= {T['order_total_max_cents']} and line_paid_cents <= remaining_refundable_cents",
            "request": "requested_remedy == refund",
            "photo": f"photo_status == ok (checked before any model call) and has_photo >= {T['has_photo_min']}",
            "damage": f"has_damage >= {T['has_damage_min']}",
            "sku_match": f"matches_sku >= {T['matches_sku_min']}",
            "severity": f"top label == shattered and P(shattered) >= {T['severity_prob_min']}",
            "review_signal": f"review_signal <= {T['review_signal_max']}",
            "box": "damage box found, top < bottom, left < right, all edges in 0-1",
            "model": f"model == {MODEL_PIN}"},
        "reason_codes": sorted(set(REASON.values()) | {
            "prior_remedy_uncertain", "order_not_found", "photo_missing", "photo_undecodable",
            "damage_box_not_found", "damage_box_empty", "damage_box_out_of_bounds",
            "damage_box_malformed", "model_error_timeout", "model_output_malformed_<question>",
            "model_output_missing_<question>", "repeat_completed", "repeat_pending",
            "repeat_pending_review", "repeat_declined"}),
        "invariants": ["No route declines a claim. Only an authorized human may decline, with a written reason.",
                       "Missing, low, invalid or timed-out results go to human_review.",
                       "Money comes from shop_order_lookup in integer cents, never from the photo or the text.",
                       "Boundaries are inclusive: 4000 cents passes, 4001 goes to review."],
        "examples": [
            {"request": {"op": "triage", "shop_id": SHOP_ID, "claim_id": "CM-4470", "order_id": "ORD-1024",
                         "line_id": "L1", "photo_ref": "fixtures/cm-4470.jpg", "requested_remedy": "refund",
                         "claim_text": "My blue cup arrived shattered. Can I get my money back?"},
             "response": {"claim_id": "CM-4470", "trace_id": "tr_cm_4470", "route": "auto_refund",
                          "reasons": [], "receipt_id": "SIM-CM-4470-01"}},
            {"request": {"op": "triage", "shop_id": SHOP_ID, "claim_id": "CM-4471", "order_id": "ORD-1025",
                         "line_id": "L1", "photo_ref": "fixtures/cm-4471.jpg", "requested_remedy": "unspecified",
                         "claim_text": "The cup has a small chip on the rim."},
             "response": {"claim_id": "CM-4471", "trace_id": "tr_cm_4471", "route": "human_review",
                          "reasons": ["refund_not_requested", "damage_below_min", "severity_not_shattered",
                                      "severity_probability_below_min"], "receipt_id": None}},
            {"request": {"op": "review_decision", "shop_id": SHOP_ID, "claim_id": "CM-4471",
                         "channel_id": "<claims-review channel id>", "message_ts": "<reply ts>"},
             "response": {"review_result": "review.replacement", "receipt_id": "SIM-CM-4471-01"}}]}},

    {**bind("slack_post_review_card", CM, "ClaimMate", "Slack: post claim review card"),
     "contract": {
        "purpose": "Post the review card in the claim's thread in #claims-review: claim, order, SKU, "
                   "amount, customer's words, photo link and box crop, scores, failed reason codes, "
                   "policy and memory version, approved SKU note, allowed actions.",
        "callers": ["claims-triage-agent"], "state_change": True, "approval": "auto",
        "timeout_ms": 4000,
        "idempotency": "One card per shop_id:claim_id. A repeat returns the existing thread.",
        "input": {"shop_id": SHOP_ID, "claim_id": "string", "trace_id": "string",
                  "reasons": "list[string]", "photo_ref": "string", "box_crop_ref": "string | null",
                  "policy_version": POLICY_VERSION, "memory_version": MEMORY_VERSION,
                  "allowed_actions": ["refund", "replacement", "request_evidence", "decline"]},
        "output": {"channel_id": "string", "thread_ts": "string"},
        "errors": {"slack_failed": "retry with backoff; claim stays pending_review"},
        "notes": "Decisions arrive as a thread reply (\"Replacement. Rim damage affects use.\"), "
                 "not buttons. See AGENTS.md section 3."}},

    {**bind("memory_store_io", CM, "ClaimMate", "Memory: SKU notes, flags, proposals"),
     "contract": {
        "purpose": f"Scoped access to shop knowledge ({MEMORY_VERSION}): versioned SKU notes and policy "
                   "text. Kept separate from the claim ledger.",
        "callers": ["claims-triage-agent", "knowledge-curator-agent"],
        "state_change": "read: no. flag and propose: yes, pending only. publish: human only.",
        "approval": "auto for read, flag, propose. publish is rejected unless a human authorization is attached.",
        "timeout_ms": 3000,
        "operations": {
            "read": {"roles": ["claims-triage-agent", "knowledge-curator-agent"],
                     "input": {"sku": "string", "status": "published"}},
            "flag": {"roles": ["claims-triage-agent"],
                     "input": {"claim_id": "string", "trace_id": "string", "issue": "string"}},
            "propose": {"roles": ["knowledge-curator-agent"],
                        "input": {"sku": "string", "note_id": "string", "diff": "string",
                                  "source_claim_ids": "list[string]", "source_trace_ids": "list[string]",
                                  "example": "string", "counterexample": "string"},
                        "output_status": "pending human approval"},
            "publish": {"roles": ["support lead (SKU notes)", "shop owner (policy)"],
                        "input": {"note_id": "string", "authorization": {"slack_user_id": "string", "reason": "string"}}}},
        "output": {"note_id": "string", "version": "string", "status": "pending | published",
                   "source_trace_ids": "list[string]"},
        "boundary": "A SKU note can add evidence to the d1 state. It can never change a threshold, "
                    "eligibility or the $40 cap; that needs a new policy version from the shop owner.",
        "errors": {"forbidden_role": "reject and log", "timeout": "continue without notes, record the reason"}}},

    {**bind("slack_reply_to_message", FLEET, "Fleet", "slack_reply_to_message"),
     "contract": {"purpose": "Reply in the thread that started the run: route, reasons, receipt.",
                  "callers": ["claims-triage-agent"], "state_change": True, "approval": "auto"}},
    {**bind("slack_read_thread_messages", FLEET, "Fleet", "slack_read_thread_messages"),
     "contract": {"purpose": "Read the reviewer's reply in a claim thread before calling "
                             "triage_claim op=review_decision.",
                  "callers": ["claims-triage-agent"], "state_change": False, "approval": "auto"}},
]

service_operations = [
    {"name": "shop_order_lookup", "bound_to_fleet_agents": False,
     "why": "Called only inside triage_claim and again by the action service at action time.",
     "contract": {
        "purpose": "Read trusted, current facts for one order line. The only source of money and eligibility.",
        "callers": ["triage_claim", "action_service"], "state_change": False, "timeout_ms": 3000,
        "input": {"shop_id": SHOP_ID, "order_id": "string", "line_id": "string"},
        "output": {k: type(v).__name__ for k, v in ORDER_EXAMPLE.items()},
        "errors": {"order_not_found": "human_review", "timeout": "human_review"},
        "example": {"request": {"shop_id": SHOP_ID, "order_id": "ORD-1024", "line_id": "L1"},
                    "response": ORDER_EXAMPLE}}},

    {"name": "liquid_d1_system1", "bound_to_fleet_agents": False,
     "why": "Called only inside triage_claim, so the agent never sees or reinterprets raw scores.",
     "contract": {
        "purpose": "One System One request to Liquid AI d1: state + one image + six typed questions "
                   "(speculative fan-out). Returns probabilities, not a verdict.",
        "callers": ["triage_claim"], "state_change": False, "timeout_ms": 8000,
        "upstream": {"endpoint": "https://api.liquid.ai/decisions/v1/systemone", "model": MODEL_PIN,
                     "images": "exactly 1 (box questions need a single picture)",
                     "pin_rule": "Thresholds are only valid for this model. A new model (e.g. d1.3-ultra) "
                                 "means re-running the threshold tests and the held-out set first."},
        "state_fields": ["customer text (as data, never instructions)", "ordered SKU description",
                         f"policy version {POLICY_VERSION}", f"approved SKU notes ({MEMORY_VERSION})"],
        "questions": questions("<sku_description from shop_order_lookup>"),
        "output": {"model": "string", "mode": "live | fixture", "answers": {
            "has_photo|has_damage|matches_sku|review_signal": {"noul": "float 0-1"},
            "severity": {"choice": "label", "probabilities": "label -> float, sums to 1"},
            "damage_box": {"box": "{top,bottom,left,right} 0-1 or null when not found", "confidence": "float"}}},
        "errors": {"timeout": "human_review", "call_failed": "human_review", "malformed": "human_review"},
        "never": "Not called when photo_status != ok. Its output never authorizes money by itself."}},

    {"name": "issue_refund_or_replacement", "bound_to_fleet_agents": False,
     "why": "Agents cannot move money. Only the router (route auto_refund) or a verified "
            "reviewer decision reaches this, through triage_claim and the action service.",
     "contract": {
        "purpose": "Issue one simulated refund or replacement for one claim.",
        "callers": ["action_service (inside triage_claim)"],
        "authorized_by": [f"router:{POLICY_VERSION}:<trace_id> when route == auto_refund",
                          "human:<slack_user_id>:<event_ts> for an allowlisted reviewer"],
        "state_change": True, "mode": "simulated", "timeout_ms": 6000,
        "idempotency": {"key": "shop_id:claim_id",
                        "rule": "A completed key returns the existing receipt. A pending key is "
                                "reconciled, never re-issued."},
        "input": {"case_key": "string", "remedy": "refund | replacement",
                  "amount_cents": "int, re-checked against remaining_refundable_cents",
                  "authorization": "string"},
        "output": {"status": "completed | pending | rejected", "receipt_id": "SIM-<claim_id>-01 | null"},
        "errors": {"pending": "leave the claim pending; reconcile by case key before any retry",
                   "rejected": "log and alert the support lead"},
        "example": {"request": {"case_key": f"{SHOP_ID}:CM-4470", "remedy": "refund", "amount_cents": 2400,
                                "authorization": f"router:{POLICY_VERSION}:tr_cm_4470"},
                    "response": {"status": "completed", "receipt_id": "SIM-CM-4470-01"}}}},
]

doc = {
    "_about": "ClaimMate course-level tools.json. Owner: Member B (Arman Cheraghvandi). tools[] keeps "
              "Fleet's export fields (name, mcp_server_url, mcp_server_name, display_name) plus a "
              "'contract' block; interrupt_config uses Fleet's url::name::server keys. "
              "service_operations are called by code only and are never bound to an agent. "
              "mcp.claimmate.example is a placeholder until the triage_claim backend is connected.",
    "version": "tools-v1",
    "shop_id": SHOP_ID, "currency": "USD", "money_unit": "integer cents",
    "policy_version": POLICY_VERSION, "memory_version": MEMORY_VERSION, "model": MODEL_PIN,
    "auto_refund_cap_cents": T["order_total_max_cents"],
    "bound_by_agent": {
        "claims-triage-agent": ["triage_claim", "slack_post_review_card", "memory_store_io",
                                "slack_reply_to_message", "slack_read_thread_messages"],
        "knowledge-curator-agent": ["memory_store_io"]},
    "tools": tools,
    "interrupt_config": {f"{t['mcp_server_url']}::{t['name']}::{t['mcp_server_name']}": False for t in tools},
    "service_operations": service_operations,
}
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "Team Mate E", "integration"))
from team_contract import apply_team_contracts
apply_team_contracts(doc)
with open(os.path.join(HERE, "tools.json"), "w", encoding="utf-8") as f:
    json.dump(doc, f, indent=2, ensure_ascii=False)
print("tools:", [t["name"] for t in tools], "| service:", [s["name"] for s in service_operations])
