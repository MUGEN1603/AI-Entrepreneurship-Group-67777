"""Exercise the real SDK over HTTP, including transport-bound authorization."""
from __future__ import annotations

import asyncio
import importlib.util
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest


MCP_AVAILABLE = bool(importlib.util.find_spec("mcp") and importlib.util.find_spec("httpx") and importlib.util.find_spec("uvicorn"))


@unittest.skipUnless(MCP_AVAILABLE, "Optional MCP packages are not installed; core replay has no dependencies")
class MCPProtocolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from claimmate_e.demo import seed_memory
        from claimmate_e.server import provision_access
        import httpx
        cls.temp = tempfile.TemporaryDirectory(prefix="claimmate-mcp-test-")
        cls.root = Path(cls.temp.name)
        seed_memory(cls.root / "store")
        cls.access = provision_access(cls.root / "access.json")
        data = json.loads(cls.access.read_text())
        cls.tokens = {b["role"]: b["token"] for b in data["bindings"]}
        data["bindings"].append({"token": "test-other-shop-isolated-credential", "actor_id": "other-triage",
                                  "role": "triage", "shop_id": "other-shop"})
        cls.access.write_text(json.dumps(data))
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            cls.port = sock.getsockname()[1]
        cls.url = f"http://127.0.0.1:{cls.port}/mcp"
        cls.log = (cls.root / "server.log").open("w")
        cls.process = subprocess.Popen([sys.executable, "-m", "claimmate_e", "mcp", "--data", str(cls.root / "store"),
                                        "--access", str(cls.access), "--port", str(cls.port)],
                                       stdout=cls.log, stderr=cls.log,
                                       cwd=Path(__file__).resolve().parents[1])
        cls.addClassCleanup(cls.cleanup)
        for _ in range(60):
            if cls.process.poll() is not None:
                cls.log.flush()
                raise RuntimeError((cls.root / "server.log").read_text())
            try:
                if httpx.get(f"http://127.0.0.1:{cls.port}/health", timeout=.3, trust_env=False).status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(.1)
        raise RuntimeError("Local MCP test service did not become ready")

    @classmethod
    def cleanup(cls):
        cls.process.terminate()
        try:
            cls.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            cls.process.kill()
            cls.process.wait(timeout=5)
        cls.log.close()
        cls.temp.cleanup()

    def call(self, role, name, arguments, token=None):
        import httpx
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client

        async def run():
            def client_factory(**kwargs):
                return httpx.AsyncClient(trust_env=False, follow_redirects=True, **kwargs)
            async with streamablehttp_client(self.url, headers={"Authorization": "Bearer " + (token or self.tokens[role])}, httpx_client_factory=client_factory) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    if name == "__list__":
                        return await session.list_tools()
                    result = await session.call_tool(name, arguments)
                    if result.isError:
                        raise AssertionError(str(result))
                    return result.structuredContent or json.loads(result.content[0].text)
        return asyncio.run(run())

    def test_discovery_and_published_read(self):
        tools = self.call("triage", "__list__", {})
        self.assertEqual({t.name for t in tools.tools}, {"memory_store_io", "claimmate_run_evaluation", "claimmate_memory_status"})
        result = self.call("triage", "memory_store_io", {"operation": "read", "payload": {"sku": "CER-102"}})
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"]["notes"][0]["version"], 2)

    def test_rejects_missing_or_invalid_transport_credentials(self):
        import httpx
        for headers in ({}, {"Authorization": "Bearer not-a-credential"}):
            result = httpx.post(self.url, headers=headers, json={}, timeout=2, trust_env=False)
            self.assertEqual(result.status_code, 401)

    def test_payload_cannot_impersonate_lead(self):
        result = self.call("triage", "memory_store_io", {"operation": "read", "payload": {"sku": "CER-102", "role": "shop_owner"}})
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "authority_in_payload")

    def test_agent_cannot_publish_or_read_curation_audit(self):
        payload = {"proposal_id": "PROP-CER-102-V2", "expected_version": 1, "approval_reason": "Attempted agent action"}
        for role in ("triage", "curator"):
            result = self.call(role, "memory_store_io", {"operation": "publish", "payload": payload})
            self.assertFalse(result["ok"])
            self.assertEqual(result["error"], "forbidden")
        self.assertFalse(self.call("triage", "claimmate_memory_status", {})["ok"])

    def test_shop_isolation(self):
        result = self.call("triage", "memory_store_io", {"operation": "read", "payload": {"sku": "CER-102"}},
                           token="test-other-shop-isolated-credential")
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"]["notes"], [])
        injected = self.call("triage", "memory_store_io", {"operation": "read", "payload": {"sku": "CER-102", "shop_id": "other-shop"}})
        self.assertEqual(injected["error"], "shop_scope_mismatch")

    def test_authorized_publication_replay_returns_original(self):
        result = self.call("support_lead", "memory_store_io", {"operation": "publish", "payload": {
            "proposal_id": "PROP-CER-102-V2", "expected_version": 1, "approval_reason": "Replay the original approved revision"}})
        self.assertTrue(result["ok"])
        self.assertTrue(result["result"]["idempotent"])
        self.assertEqual(result["result"]["note"]["version"], 2)

    def test_service_evaluation_uses_real_memory_in_isolation(self):
        result = self.call("curator", "claimmate_run_evaluation", {})
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"]["release_gate"], "pass")
        self.assertEqual(result["result"]["learning"]["comparison_source"], "provided_versioned_memory_reader")
        self.assertEqual(result["result"]["learning"]["targeted_evidence_v1"], 0)
        self.assertEqual(result["result"]["learning"]["targeted_evidence_v2"], 4)
        state = self.call("support_lead", "claimmate_memory_status", {})
        self.assertEqual(len(state["result"]["revisions"]), 2)


if __name__ == "__main__":
    unittest.main()

