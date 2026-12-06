# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp==1.30.0"]
# ///
"""HTTP MCP adapter for the seeded ClaimMate classroom claims, including Orders 3–4.

op="triage"           intake by claim ID. Pass slack_channel_id and slack_root_ts to link the
                      case to its Slack thread; the review step requires that link.
op="review_decision"  the reviewer's reply in that thread. The service re-reads the message from
                      Slack by channel_id and message_ts and takes the author from Slack. The agent
                      never supplies an identity. Only IDs in config.json slack.reviewer_allowlist
                      (plus CLAIMMATE_REVIEWER_IDS, if set) may act.

Slack access: SLACK_BOT_TOKEN in the environment, or the file .claimmate-runtime/slack-bot-token.
The bot needs channels:history (public channel) or groups:history (private channel).
For offline checks only, CLAIMMATE_SLACK_FIXTURE names a JSON file of thread messages; every
result then reports slack_mode "fixture".
"""

import json
import os
import re
import secrets
import sqlite3
import sys
import urllib.parse
import urllib.request
from contextlib import closing
from pathlib import Path
from typing import Literal
from uuid import uuid4

import uvicorn
from mcp.server.fastmcp import FastMCP
from starlette.responses import PlainTextResponse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "Team Mate B" / "router"))
from claims_v1 import case_key
from demo_fixtures import chipped_answers, d1, demo_shop
from triage_claim import review_decision, triage

# E owns memory and the completed-feed cursor; B remains routing authority.
E_ROOT = HERE.parents[1] / "Team Mate E"
sys.path.insert(0, str(E_ROOT))
from claimmate_e.team import (extend_fixtures, ensure_ledger_identity, published_context,
                             trace_memory, historical_context)

CONFIG = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
CASES = {case["claim_id"]: case for case in CONFIG["demo_cases"].values()}
ANSWERS = {"CM-4470": d1(), "CM-4471": chipped_answers()}
SHOP = demo_shop()
extend_fixtures(CASES, ANSWERS, SHOP, d1, chipped_answers)
RUNTIME = Path(os.environ.get("CLAIMMATE_RUNTIME", HERE / ".claimmate-runtime"))
MEMORY_DATA = Path(os.environ.get("CLAIMMATE_MEMORY_DATA", RUNTIME / "section-e-memory"))
PORT = int(os.environ.get("PORT", "8765"))
mcp = FastMCP("ClaimMate Triage", host="127.0.0.1", port=PORT,
              stateless_http=True, json_response=True)


MENTION = re.compile(r"<[@#!][^>]*>")


def reviewer_allowlist() -> list[str]:
    extra = [i.strip() for i in os.environ.get("CLAIMMATE_REVIEWER_IDS", "").split(",") if i.strip()]
    return list(CONFIG["slack"]["reviewer_allowlist"]) + extra


def slack_token() -> str:
    token = os.environ.get("SLACK_BOT_TOKEN", "").strip()
    tokenfile = RUNTIME / "slack-bot-token"
    if not token and tokenfile.exists():
        token = tokenfile.read_text(encoding="utf-8").strip()
    if not token:
        raise ValueError("Slack access is not configured, so the reviewer reply cannot be verified.")
    return token


def fetch_thread_message(channel_id: str, root_ts: str, message_ts: str) -> tuple[dict, str]:
    """Return (message, slack_mode) for message_ts inside the thread rooted at root_ts.
    The message comes from Slack itself, never from the caller."""
    fixture = os.environ.get("CLAIMMATE_SLACK_FIXTURE")
    if fixture:
        thread = json.loads(Path(fixture).read_text(encoding="utf-8")).get(f"{channel_id}:{root_ts}", [])
        return next((m for m in thread if m.get("ts") == message_ts), None), "fixture"
    query = urllib.parse.urlencode({"channel": channel_id, "ts": root_ts, "oldest": message_ts,
                                    "latest": message_ts, "inclusive": "true", "limit": 10})
    request = urllib.request.Request(f"https://slack.com/api/conversations.replies?{query}",
                                     headers={"Authorization": f"Bearer {slack_token()}"})
    with urllib.request.urlopen(request, timeout=10) as response:
        body = json.loads(response.read().decode("utf-8"))
    if not body.get("ok"):
        raise ValueError(f"Slack could not return the thread: {body.get('error', 'unknown error')}.")
    return next((m for m in body.get("messages", []) if m.get("ts") == message_ts), None), "live"


def normalize_review_text(text: str) -> str:
    """Drop Slack mentions and turn "Request evidence. ..." into "request_evidence. ..."."""
    text = MENTION.sub(" ", text).strip()
    head, dot, rest = text.partition(".")
    return "_".join(head.lower().split()) + dot + rest


def apply_review(claim_id: str, channel_id: str | None, message_ts: str | None) -> dict:
    if not channel_id or not message_ts:
        raise ValueError("review_decision needs channel_id and message_ts of the reviewer's reply.")
    key = case_key(CONFIG["shop_id"], claim_id)
    with closing(sqlite3.connect(RUNTIME / "ledger.sqlite3", timeout=15)) as db:
        link = db.execute("SELECT channel_id, root_ts FROM threads WHERE case_key=?", (key,)).fetchone()
    if link is None:
        raise ValueError("This claim is not linked to a Slack thread. Run triage with "
                         "slack_channel_id and slack_root_ts first.")
    if channel_id != link[0]:
        raise ValueError("That message is not in the claim's channel.")
    message, slack_mode = fetch_thread_message(link[0], link[1], message_ts)
    if message is None or message.get("thread_ts") != link[1] or message_ts == link[1]:
        raise ValueError("That message is not a reply in this claim's thread.")
    if message.get("bot_id") or message.get("subtype") or not message.get("user"):
        raise ValueError("Only a person's reply can be a review decision.")
    event = {"shop_id": CONFIG["shop_id"], "claim_id": claim_id, "slack_user_id": message["user"],
             "event_ts": message_ts, "text": normalize_review_text(message.get("text", ""))}
    trace_id = str(uuid4())
    with closing(sqlite3.connect(RUNTIME / "ledger.sqlite3", timeout=15)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT state FROM claims WHERE case_key=?", (key,)).fetchone()
        ledger = {key: json.loads(row[0])} if row else {}
        result = review_decision(event, reviewer_allowlist(), ledger)
        if result["changed"]:
            db.execute("UPDATE claims SET state=? WHERE case_key=?", (json.dumps(ledger[key]), key))
        state = ledger.get(key, {})
        decision, _, reason = event["text"].partition(".")
        output = {"shop_id": CONFIG["shop_id"], "claim_id": claim_id, "sku": CASES[claim_id]["sku"], "op": "review_decision",
                  "result": result["result"], "changed": result["changed"],
                  "status": state.get("status"), "receipt_id": state.get("receipt_id"),
                  "reviewer_slack_id": message["user"],
                  "decision": decision if result["changed"] else None,
                  "reason": reason.strip() if result["changed"] else None,
                  "trace_id": trace_id,
                  "slack": {"channel_id": link[0], "thread_ts": link[1], "message_ts": message_ts},
                  "slack_mode": slack_mode, "action_mode": "simulated"}
        db.execute("INSERT INTO calls (case_key, result) VALUES (?, ?)", (key, json.dumps(output)))
        return output


@mcp.tool()
def triage_claim(claim_id: str, op: Literal["triage", "review_decision"] = "triage",
                 shop_id: str | None = None,
                 order_id: str | None = None, line_id: str | None = None,
                 photo_ref: str | None = None, claim_text: str | None = None,
                 requested_remedy: str | None = None,
                 slack_channel_id: str | None = None, slack_root_ts: str | None = None,
                 channel_id: str | None = None, message_ts: str | None = None) -> dict:
    """Process a seeded synthetic claim by ID. Report the returned route, reasons and any receipt.
    A repeat includes its current state and the original routing decision. Scores are fixtures.

    op="triage": pass slack_channel_id and slack_root_ts (the claim thread's parent message) so a
    reviewer can resolve the case in that thread.
    op="review_decision": pass channel_id and message_ts of the reviewer's reply in the claim
    thread. The service reads the author and text from Slack. Report the result and any receipt.
    """
    case = CASES.get(claim_id)
    if case is None or shop_id not in (None, CONFIG["shop_id"]):
        raise ValueError("No seeded claim matches that shop and claim ID.")
    if op == "review_decision":
        return apply_review(claim_id, channel_id, message_ts)
    supplied = dict(order_id=order_id, line_id=line_id, photo_ref=photo_ref,
                    claim_text=claim_text, requested_remedy=requested_remedy)
    for field, value in supplied.items():
        if value is not None and value != case[field]:
            raise ValueError(f"{field} conflicts with the seeded claim.")
    claim = {**case, "shop_id": CONFIG["shop_id"], "customer_text": case["claim_text"],
             "photo_status": "ok"}
    key = case_key(claim["shop_id"], claim_id)
    with closing(sqlite3.connect(RUNTIME / "ledger.sqlite3", timeout=15)) as db, db:
        # Serialize intake for the same claim, including calls from independent MCP sessions.
        db.execute("BEGIN IMMEDIATE")
        prior = db.execute("SELECT state, first_result FROM claims WHERE case_key=?", (key,)).fetchone()
        ledger = {key: json.loads(prior[0])} if prior else {}
        previous = json.loads(prior[1]) if prior else None
        # A repeat preserves the memory context actually used at original intake.
        context = historical_context(previous) if previous is not None else published_context(
            MEMORY_DATA, claim["shop_id"], case["sku"])
        # Fixed typed scores are fixtures. The retrieved note supplies reviewer
        # evidence, never score edits, threshold changes or a new action right.
        answers = None if context["status"] == "unavailable" else ANSWERS[claim_id]
        result = triage(claim, SHOP, answers, ledger, str(uuid4()))
        memory = trace_memory(context, result["memory_version"])
        if context["status"] == "unavailable" and previous is None:
            result["reasons"].append("memory_unavailable")
        first = previous if previous is not None else {
            "route": result["route"], "reasons": result["reasons"], "trace_id": result["trace_id"],
            "sku": case["sku"], **memory}
        if prior is None:
            db.execute("INSERT INTO claims VALUES (?, ?, ?)",
                       (key, json.dumps(ledger[key]), json.dumps(first)))
        if slack_channel_id and slack_root_ts:
            # The first thread a claim is posted in stays its review thread.
            db.execute("INSERT OR IGNORE INTO threads VALUES (?, ?, ?)",
                       (key, slack_channel_id, slack_root_ts))
        output = {"shop_id": claim["shop_id"], "claim_id": claim_id, "order_id": case["order_id"], "sku": case["sku"],
                  "route": result["route"], "reasons": result["reasons"],
                  "status": ledger[key]["status"], "receipt_id": result.get("receipt_id"),
                  "trace_id": result["trace_id"], "initial_decision": first,
                  "policy_version": result["policy_version"], **memory,
                  "memory_read_at": "original_intake" if prior else "this_intake",
                  "routing_trace": {**{k: v for k, v in result["trace"].items() if k != "action"}, **memory},
                  "model_mode": "fixture", "action_mode": "simulated"}
        db.execute("INSERT INTO calls (case_key, result) VALUES (?, ?)", (key, json.dumps(output)))
        return output


def create_app():
    RUNTIME.mkdir(parents=True, exist_ok=True, mode=0o700)
    keyfile = RUNTIME / "fleet-key"
    if not keyfile.exists():
        with os.fdopen(os.open(keyfile, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(secrets.token_urlsafe(32))
    key = keyfile.read_bytes()
    if len(key) < 32:
        raise RuntimeError("Fleet key is missing or incomplete.")
    with closing(sqlite3.connect(RUNTIME / "ledger.sqlite3")) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS claims (case_key TEXT PRIMARY KEY, "
                   "state TEXT NOT NULL, first_result TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS calls (id INTEGER PRIMARY KEY, "
                   "case_key TEXT NOT NULL, result TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS threads (case_key TEXT PRIMARY KEY, "
                   "channel_id TEXT NOT NULL, root_ts TEXT NOT NULL)")
        ensure_ledger_identity(db)
    service = mcp.streamable_http_app()

    async def app(scope, receive, send):
        if scope["type"] == "http":
            provided = dict(scope["headers"]).get(b"x-claimmate-key", b"")
            if not secrets.compare_digest(provided, key):
                await PlainTextResponse("Missing or invalid demo key", status_code=401)(scope, receive, send)
                return
        await service(scope, receive, send)

    return app


if __name__ == "__main__":
    uvicorn.run(create_app(), host="127.0.0.1", port=PORT)
