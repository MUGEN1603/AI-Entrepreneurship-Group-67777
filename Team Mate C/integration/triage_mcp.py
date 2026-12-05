# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp==1.30.0"]
# ///
"""HTTP MCP adapter for the two seeded ClaimMate classroom claims."""

import json
import os
import secrets
import sqlite3
import sys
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
from triage_claim import triage

CONFIG = json.loads((HERE / "config.json").read_text())
CASES = {case["claim_id"]: case for case in CONFIG["demo_cases"].values()}
ANSWERS = {"CM-4470": d1(), "CM-4471": chipped_answers()}
SHOP = demo_shop()
RUNTIME = Path(os.environ.get("CLAIMMATE_RUNTIME", HERE / ".claimmate-runtime"))
PORT = int(os.environ.get("PORT", "8765"))
mcp = FastMCP("ClaimMate Triage", host="127.0.0.1", port=PORT,
              stateless_http=True, json_response=True)


@mcp.tool()
def triage_claim(claim_id: str, op: Literal["triage"] = "triage", shop_id: str | None = None,
                 order_id: str | None = None, line_id: str | None = None,
                 photo_ref: str | None = None, claim_text: str | None = None,
                 requested_remedy: str | None = None) -> dict:
    """Process a seeded synthetic claim by ID. Report the returned route, reasons and any receipt.
    A repeat includes its current state and the original routing decision. Scores are fixtures.
    """
    case = CASES.get(claim_id)
    if case is None or shop_id not in (None, CONFIG["shop_id"]):
        raise ValueError("No seeded claim matches that shop and claim ID.")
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
        result = triage(claim, SHOP, ANSWERS[claim_id], ledger, str(uuid4()))
        first = json.loads(prior[1]) if prior else {
            "route": result["route"], "reasons": result["reasons"], "trace_id": result["trace_id"]}
        if prior is None:
            db.execute("INSERT INTO claims VALUES (?, ?, ?)",
                       (key, json.dumps(ledger[key]), json.dumps(first)))
        output = {"shop_id": claim["shop_id"], "claim_id": claim_id, "order_id": case["order_id"],
                  "route": result["route"], "reasons": result["reasons"],
                  "status": ledger[key]["status"], "receipt_id": result.get("receipt_id"),
                  "trace_id": result["trace_id"], "initial_decision": first,
                  "policy_version": result["policy_version"], "memory_version": result["memory_version"],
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
