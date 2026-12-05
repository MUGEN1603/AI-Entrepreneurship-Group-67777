# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp==1.30.0"]
# ///
"""Exercise the classroom adapter over HTTP using a temporary database and key."""
import asyncio
from contextlib import asynccontextmanager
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

    with sqlite3.connect(runtime / "ledger.sqlite3") as db:
        assert db.execute("SELECT count(*) FROM claims").fetchone()[0] == 2
        assert db.execute("SELECT count(*) FROM calls").fetchone()[0] == 7
    print(json.dumps({"transport": "MCP over loopback HTTP", "tools": tools,
                      "first_chipped_call": chipped,
                      "concurrent_clear_routes": sorted(r["route"] for r in clears),
                      "after_restart": {"chipped": repeat["route"], "clear": refund["route"]},
                      "verified_cases": 2, "successful_calls": 7}, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        asyncio.run(main(Path(directory)))
