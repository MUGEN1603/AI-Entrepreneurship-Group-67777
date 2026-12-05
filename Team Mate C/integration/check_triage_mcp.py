# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp==1.30.0"]
# ///
"""Exercise the classroom adapter over HTTP using a temporary database and key.

The review section uses a recorded Slack thread (CLAIMMATE_SLACK_FIXTURE) in place of the
Slack API, so it checks the adapter's rules offline. A live run still needs SLACK_BOT_TOKEN.
"""
import asyncio
from contextlib import asynccontextmanager, closing
import json
import os
from pathlib import Path
import socket
import sqlite3
import sys
import tempfile

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

HERE = Path(__file__).resolve().parent

# Recorded Slack thread for the review checks. IDs are synthetic, not workspace IDs.
CHANNEL, ROOT = "CDEMOREVIEW", "1796500000.000100"
REVIEWER, OBSERVER = "UDEMOREVIEWER", "UDEMOOBSERVER"
SLACK_THREAD = {f"{CHANNEL}:{ROOT}": [
    {"ts": ROOT, "user": "UCUSTOMERDESK", "text": "<@UCLAIMMATE> please process CM-4471"},
    {"ts": "1796500000.000200", "thread_ts": ROOT, "user": OBSERVER,
     "text": "Refund. Looks fine to me."},
    {"ts": "1796500000.000300", "thread_ts": ROOT, "user": REVIEWER, "text": "Replacement"},
    {"ts": "1796500000.000400", "thread_ts": ROOT, "bot_id": "BCLAIMMATE", "user": "UCLAIMMATE",
     "text": "Replacement. Rim damage affects use."},
    {"ts": "1796500000.000500", "thread_ts": ROOT, "user": REVIEWER,
     "text": "Replacement. Rim damage affects use."},
    {"ts": "1796500000.000600", "thread_ts": ROOT, "user": REVIEWER,
     "text": "Refund. Changed my mind."},
]}


@asynccontextmanager
async def server(runtime):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}/mcp"
    proc = await asyncio.create_subprocess_exec(
        sys.executable, "-B", str(HERE / "triage_mcp.py"),
        stdout=sys.stderr, env={**os.environ, "PORT": str(port), "CLAIMMATE_RUNTIME": str(runtime)})
    try:
        async with httpx.AsyncClient(trust_env=False) as client:
            for _ in range(100):
                if proc.returncode is not None:
                    raise RuntimeError("Server exited during startup")
                try:
                    response = await client.get(url)
                    assert response.status_code == 401
                    break
                except httpx.ConnectError:
                    await asyncio.sleep(.1)
            else:
                raise RuntimeError("Server did not start")
            assert (await client.get(url, headers={"X-ClaimMate-Key": "wrong"})).status_code == 401
        yield url
    finally:
        if proc.returncode is None:
            proc.terminate()
        await proc.wait()


@asynccontextmanager
async def session(url, runtime):
    key = (runtime / "fleet-key").read_text()
    async with httpx.AsyncClient(headers={"X-ClaimMate-Key": key}, trust_env=False) as client:
        async with streamable_http_client(url, http_client=client) as (reader, writer, _):
            async with ClientSession(reader, writer) as peer:
                await peer.initialize()
                yield peer


async def call(url, runtime, **params):
    async with session(url, runtime) as peer:
        result = await peer.call_tool("triage_claim", params)
        assert not result.isError, result.content
        return json.loads(result.content[0].text)


async def refused(url, runtime, **params):
    async with session(url, runtime) as peer:
        return (await peer.call_tool("triage_claim", params)).isError


async def review(url, runtime, ts):
    return await call(url, runtime, op="review_decision", claim_id="CM-4471",
                      channel_id=CHANNEL, message_ts=ts)


async def main(runtime):
    async with server(runtime) as url:
        async with session(url, runtime) as peer:
            tools = [t.name for t in (await peer.list_tools()).tools]
            assert tools == ["triage_claim"]
            for args in ({"claim_id": "UNKNOWN"}, {"claim_id": "CM-4471", "shop_id": "unknown"},
                         {"claim_id": "CM-4471", "order_id": "ORD-1024"},
                         {"claim_id": "CM-4471", "op": "review_decision"}):
                assert (await peer.call_tool("triage_claim", args)).isError
        chipped = await call(url, runtime, claim_id="CM-4471")
        assert chipped["order_id"] == "ORD-1025" and chipped["route"] == "human_review"
        assert chipped["status"] == "pending_review" and chipped["receipt_id"] is None
        assert set(chipped["reasons"]) == {"refund_not_requested", "damage_below_min",
                                         "severity_not_shattered", "severity_probability_below_min"}
        clears = await asyncio.gather(*(call(url, runtime, claim_id="CM-4470") for _ in range(4)))
        assert sum(r["route"] == "auto_refund" for r in clears) == 1
        assert sum(r["route"] == "return_existing_receipt" for r in clears) == 3
        assert all(r["receipt_id"] == "SIM-CM-4470-01" and r["order_id"] == "ORD-1024" for r in clears)

    async with server(runtime) as url:
        repeat = await call(url, runtime, claim_id="CM-4471")
        assert repeat["route"] == "return_current_state" and repeat["status"] == "pending_review"
        assert repeat["initial_decision"]["trace_id"] == chipped["trace_id"]
        refund = await call(url, runtime, claim_id="CM-4470")
        assert refund["route"] == "return_existing_receipt" and refund["receipt_id"] == "SIM-CM-4470-01"

    with closing(sqlite3.connect(runtime / "ledger.sqlite3")) as db:
        assert db.execute("SELECT count(*) FROM claims").fetchone()[0] == 2
        assert db.execute("SELECT count(*) FROM calls").fetchone()[0] == 7

    # Order 2: the reviewer's Slack reply resolves CM-4471.
    async with server(runtime) as url:
        # Not linked to a thread yet: a review is refused.
        assert await refused(url, runtime, op="review_decision", claim_id="CM-4471",
                             channel_id=CHANNEL, message_ts="1796500000.000500")
        linked = await call(url, runtime, claim_id="CM-4471",
                            slack_channel_id=CHANNEL, slack_root_ts=ROOT)
        assert linked["route"] == "return_current_state" and linked["status"] == "pending_review"
        # Wrong channel, the thread's own parent, a bot message and an unknown message are refused.
        for args in ({"channel_id": "COTHER", "message_ts": "1796500000.000500"},
                     {"channel_id": CHANNEL, "message_ts": ROOT},
                     {"channel_id": CHANNEL, "message_ts": "1796500000.000400"},
                     {"channel_id": CHANNEL, "message_ts": "1796500000.000999"}):
            assert await refused(url, runtime, op="review_decision", claim_id="CM-4471", **args)
        observer = await review(url, runtime, "1796500000.000200")
        assert observer["result"] == "review.unauthorized" and not observer["changed"]
        assert observer["status"] == "pending_review" and observer["receipt_id"] is None
        no_reason = await review(url, runtime, "1796500000.000300")
        assert no_reason["result"] == "review.reason_required" and not no_reason["changed"]
        decided = await review(url, runtime, "1796500000.000500")
        assert decided["result"] == "review.replacement" and decided["changed"]
        assert decided["receipt_id"] == "SIM-CM-4471-01" and decided["status"] == "completed"
        assert decided["reviewer_slack_id"] == REVIEWER
        assert decided["reason"] == "Rim damage affects use." and decided["slack_mode"] == "fixture"
        again = await review(url, runtime, "1796500000.000500")
        assert again["result"] == "review.duplicate_ignored" and again["receipt_id"] == "SIM-CM-4471-01"

    async with server(runtime) as url:
        late = await review(url, runtime, "1796500000.000600")
        assert late["result"] == "review.duplicate_ignored" and not late["changed"]
        assert late["receipt_id"] == "SIM-CM-4471-01"
        closed = await call(url, runtime, claim_id="CM-4471")
        assert closed["route"] == "return_existing_receipt" and closed["receipt_id"] == "SIM-CM-4471-01"

    with closing(sqlite3.connect(runtime / "ledger.sqlite3")) as db:
        state = json.loads(db.execute("SELECT state FROM claims WHERE case_key='ceramics-demo:CM-4471'")
                           .fetchone()[0])
        assert state["status"] == "completed" and state["remedy"] == "replacement"
        assert state["authorization"] == f"human:{REVIEWER}:1796500000.000500"
        calls = db.execute("SELECT count(*) FROM calls").fetchone()[0]
    print(json.dumps({"transport": "MCP over loopback HTTP", "tools": tools,
                      "first_chipped_call": chipped,
                      "concurrent_clear_routes": sorted(r["route"] for r in clears),
                      "after_restart": {"chipped": repeat["route"], "clear": refund["route"]},
                      "review": {"slack_mode": "fixture",
                                 "refused_before_thread_link": True,
                                 "refused_messages": ["wrong channel", "thread parent", "bot message",
                                                      "unknown message"],
                                 "unauthorized": observer["result"],
                                 "missing_reason": no_reason["result"],
                                 "authorized": decided,
                                 "repeat": again["result"],
                                 "later_decision_after_restart": late["result"],
                                 "intake_after_close": closed["route"],
                                 "completed_actions": 1},
                      "verified_cases": 2, "successful_calls": calls}, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        fixture = Path(directory) / "slack-thread.json"
        fixture.write_text(json.dumps(SLACK_THREAD), encoding="utf-8")
        os.environ["CLAIMMATE_SLACK_FIXTURE"] = str(fixture)
        os.environ["CLAIMMATE_REVIEWER_IDS"] = REVIEWER
        runtime = Path(directory) / "runtime"
        runtime.mkdir()
        asyncio.run(main(runtime))
