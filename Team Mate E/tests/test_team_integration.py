"""Direct backend integration, not a live Fleet/Slack/MCP protocol test.

Uses the actual C adapter and B router, with only transport registration stubbed
and Slack messages from an explicitly synthetic fixture. No network or SDK needed.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from claimmate_e.memory import MemoryStore, Principal, MemoryOperationError
from claimmate_e.team import CompletedClaims, SHOP, SKU, NOTE, FACT_TAG, CONTROL_TAG, published_context

REPO = Path(__file__).resolve().parents[2]
C_PATH = REPO / "Team Mate C" / "integration" / "triage_mcp.py"
CURATOR = Principal("synthetic-test-curator", "curator", SHOP)
LEAD = Principal("synthetic-test-support-lead", "support_lead", SHOP)
REVIEWER = "SYNTHETIC-REVIEWER"


class TransportRegistrationOnly:
    def __init__(self, *args, **kwargs):
        pass
    def tool(self, *args, **kwargs):
        return lambda fn: fn
    def streamable_http_app(self):
        async def uncalled(*args):
            raise AssertionError("Transport must not be used by a direct backend test")
        return uncalled


def load_adapter():
    modules = {}
    for name in ("mcp", "mcp.server", "mcp.server.fastmcp", "uvicorn", "starlette", "starlette.responses"):
        modules[name] = types.ModuleType(name)
    modules["mcp.server.fastmcp"].FastMCP = TransportRegistrationOnly
    modules["starlette.responses"].PlainTextResponse = object
    with patch.dict(sys.modules, modules):
        spec = importlib.util.spec_from_file_location("claimmate_team_c_direct_test", C_PATH)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    return mod


@unittest.skipUnless(C_PATH.is_file(), "Team integration needs sibling Team Mate B and C directories")
class TeamIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="claimmate-team-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.runtime = self.root / "c-runtime"
        self.memory = self.root / "memory"
        self.slack = self.root / "slack-fixture.json"
        self.messages = {}
        self.slack.write_text("{}")
        self.env = patch.dict(os.environ, {"CLAIMMATE_RUNTIME": str(self.runtime),
                            "CLAIMMATE_MEMORY_DATA": str(self.memory),
                            "CLAIMMATE_SLACK_FIXTURE": str(self.slack),
                            "CLAIMMATE_REVIEWER_IDS": REVIEWER})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.c = load_adapter()
        self.c.create_app()  # actual ledger init and identity migration
        self.ledger = self.runtime / "ledger.sqlite3"
        self.feed = CompletedClaims(self.ledger, self.memory)
        self.store = MemoryStore(self.memory)
        self.thread = {}
        self.counter = 0

    def intake(self, claim_id):
        if claim_id not in self.thread:
            self.counter += 1
            self.thread[claim_id] = f"1796400000.{self.counter:06d}"
        return self.c.triage_claim(claim_id, slack_channel_id="SYNTHETIC-CHANNEL", slack_root_ts=self.thread[claim_id])

    def review(self, claim_id, text, actor=REVIEWER, repeat=False):
        root = self.thread[claim_id]
        key = f"SYNTHETIC-CHANNEL:{root}"
        messages = self.messages.setdefault(key, [])
        if not repeat:
            self.counter += 1
            messages.append({"ts": f"1796400001.{self.counter:06d}", "thread_ts": root, "user": actor, "text": text})
            self.slack.write_text(json.dumps(self.messages))
        return self.c.triage_claim(claim_id, op="review_decision", channel_id="SYNTHETIC-CHANNEL", message_ts=messages[-1]["ts"])

    def seed_development(self, control=True):
        for claim_id in ("CM-4480", "CM-4481", "CM-4482"):
            self.assertEqual(self.intake(claim_id)["route"], "human_review")
        p1 = self.review("CM-4480", f"Decline. {FACT_TAG} Intact speckles match the authored product reference.")
        p2 = self.review("CM-4481", f"Decline. {FACT_TAG} Second distinct cup matches the reference; rim intact.")
        self.assertEqual(p1["result"], "review.declined")
        self.assertEqual(p2["result"], "review.declined")
        rim = self.review("CM-4482", f"Replacement. {CONTROL_TAG} Material missing at the rim.") if control else None
        return p1, p2, rim

    def publish(self, proposal):
        return self.store.dispatch(LEAD, "publish", {"proposal_id": proposal["proposal_id"],
                  "expected_version": proposal["base_version"],
                  "approval_reason": "Explicitly synthetic support-lead approval for direct integration regression."})["note"]

    def test_orders_3_4_connected_loop(self):
        clear = self.intake("CM-4470")
        self.assertEqual(clear["route"], "auto_refund")
        self.assertEqual(self.intake("CM-4470")["receipt_id"], clear["receipt_id"])
        pending = self.intake("CM-4471")
        self.assertEqual(pending["status"], "pending_review")
        unauthorized = self.review("CM-4471", "Replacement. No authorization.", "SYNTHETIC-OBSERVER")
        self.assertEqual(unauthorized["result"], "review.unauthorized")
        p1, p2, _ = self.seed_development(control=False)
        a = self.feed.run(CURATOR)
        self.assertEqual({r["claim_id"] for r in a["records"]}, {"CM-4470", "CM-4480", "CM-4481"})
        self.assertEqual(a["curation"]["proposals"], [])
        self.assertEqual(self.feed.preview(CURATOR)["records"], [])
        # Pending at the old cursor, now terminal at a later call ID.
        control = self.review("CM-4482", f"Replacement. {CONTROL_TAG} Material missing at the rim.")
        duplicate = self.review("CM-4482", "", repeat=True)
        self.assertEqual(duplicate["receipt_id"], control["receipt_id"])
        self.assertFalse(duplicate["changed"])
        b = self.feed.preview(CURATOR)
        self.assertEqual([r["claim_id"] for r in b["records"]], ["CM-4482"])
        self.assertEqual(b["records"][0]["source_trace_id"], control["trace_id"])
        self.assertEqual(b["cursor_before"], a["cursor_after"])
        def fail():
            raise RuntimeError("Injected crash after immutable memory ingest, before cursor commit")
        with self.assertRaises(RuntimeError):
            self.feed.run(CURATOR, after_ingest=fail)
        self.assertEqual(self.feed.preview(CURATOR)["cursor_before"], b["cursor_before"])
        self.feed = CompletedClaims(self.ledger, self.memory)  # process restart
        c = self.feed.run(CURATOR)
        baseline = c["curation"]["proposals"][0]
        self.assertEqual(baseline["base_version"], 0)
        self.assertEqual(set(baseline["source_trace_ids"]), {p1["trace_id"], p2["trace_id"]})
        self.assertEqual(baseline["counterexample_trace_ids"], [control["trace_id"]])
        self.assertEqual(published_context(self.memory, SHOP, SKU)["notes"], [])
        with self.assertRaises(MemoryOperationError) as forbidden:
            self.store.dispatch(CURATOR, "publish", {"proposal_id": baseline["proposal_id"], "expected_version": 0, "approval_reason": "Forbidden curator attempt"})
        self.assertEqual(forbidden.exception.code, "forbidden")
        v1 = self.publish(baseline)
        self.assertEqual(v1["version"], 1)
        before = self.intake("CM-4483")
        self.assertEqual(before["memory_read"]["note_id"], NOTE)
        self.assertEqual(before["memory_read"]["version"], 1)
        self.assertEqual(before["route"], "human_review")
        self.assertNotIn("normal decoration", before["memory_read"]["notes"][0]["body"])
        d = self.feed.run(CURATOR)
        self.assertEqual(d["records"], [])
        proposal = d["curation"]["proposals"][0]
        self.assertEqual(proposal["base_version"], 1)
        self.assertEqual(published_context(self.memory, SHOP, SKU)["version"], 1)
        v2 = self.publish(proposal)
        self.assertEqual(v2["version"], 2)
        after = self.intake("CM-4484")
        chip = self.intake("CM-4485")
        for output in (after, chip):
            self.assertEqual(output["route"], "human_review")
            self.assertIsNone(output["receipt_id"])
            self.assertEqual(output["memory_version"], "sku-v2")
            self.assertEqual(output["routing_trace"]["memory_read"]["note_id"], NOTE)
            self.assertEqual(output["memory_read"]["notes"][0]["content_sha256"], v2["content_sha256"])
            self.assertIn("normal decoration", output["memory_read"]["notes"][0]["body"])
        self.assertIn("severity_not_shattered", chip["reasons"])
        self.assertIn("damage_below_min", chip["reasons"])
        self.assertEqual(self.c.ANSWERS["CM-4483"], self.c.ANSWERS["CM-4484"])
        repeat = self.intake("CM-4483")
        self.assertEqual(repeat["memory_version"], "sku-v1")
        self.assertEqual(repeat["memory_read_at"], "original_intake")
        self.assertEqual(self.feed.run(CURATOR)["records"], [])
        self.assertEqual(len(self.store.snapshot(SHOP)["traces"]), 4)
        rollback = self.store.dispatch(LEAD, "rollback", {"note_id": NOTE, "target_version": 1,
                    "expected_version": 2, "reason": "Synthetic rollback regression"})["note"]
        self.assertEqual(rollback["version"], 3)
        self.assertEqual(rollback["body"], v1["body"])
        self.assertEqual(self.feed.run(CURATOR)["curation"]["proposals"], [])
        restored = self.intake("CM-4486")
        self.assertEqual(restored["memory_version"], "sku-v3")
        self.assertEqual(restored["route"], "human_review")
        output = {"mode": "direct_backend_synthetic_fixture", "network_calls": 0,
                  "b_router_blob_sha": "f7e29c0ad3fb98b740487182cba8839670a48f0e",
                  "policy": "claims-v1", "order3": {"first_batch": a, "preview_later_final": b,
                    "injected_failure_cursor_unchanged": True, "retry_after_restart": c,
                    "next_batch": d, "pending_excluded": True, "duplicate_excluded": True},
                  "order4": {"baseline": v1, "baseline_claim": before, "pending_proposal": proposal,
                    "curator_publish_rejected": True, "published_v2": v2, "later_claim": after,
                    "chip_control": chip, "repeat_preserves_v1": repeat, "rollback": rollback,
                    "restored_claim": restored, "all_scores_synthetic": True,
                    "approvals": "synthetic_test_principals_not_real_humans"},
                  "holdout_score_inputs_equal": True,
                  "live_fleet_schedule_verified": False, "live_support_lead_approval_verified": False,
                  "independent_human_labels": "not_collected"}
        evidence = os.environ.get("CLAIMMATE_TEAM_EVIDENCE")
        if evidence:
            path = Path(evidence)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(output, indent=2) + "\n")

    def test_cursor_pagination_and_concurrent_consumers(self):
        self.intake("CM-4470")
        self.seed_development()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: CompletedClaims(self.ledger, self.memory).run(CURATOR, 3), range(2)))
        records = [r for result in results for r in result["records"]]
        while True:
            result = self.feed.run(CURATOR, 3)
            records.extend(result["records"])
            if not result["has_more"]:
                break
        self.assertEqual({r["claim_id"] for r in records}, {"CM-4470", "CM-4480", "CM-4481", "CM-4482"})
        self.assertEqual(len(records), 4)
        self.assertEqual(len(self.store.snapshot(SHOP)["traces"]), 4)
        self.assertEqual(self.feed.run(CURATOR)["records"], [])

    def test_role_scope_ledger_replacement_and_no_cursor_on_failure(self):
        self.intake("CM-4470")
        for actor in (Principal("triage", "triage", SHOP), Principal("other", "curator", "other-shop")):
            with self.assertRaises(MemoryOperationError):
                self.feed.preview(actor)
            with self.assertRaises(MemoryOperationError):
                self.feed.run(actor)
        self.assertEqual(self.feed.preview(CURATOR)["cursor_before"], 0)
        with self.assertRaises(MemoryOperationError):
            self.feed.run(CURATOR, 0)
        result = self.feed.run(CURATOR)
        with closing(sqlite3.connect(self.ledger)) as db, db:
            db.execute("UPDATE section_e_ledger_identity SET ledger_id='a-different-ledger'")
        with self.assertRaises(MemoryOperationError) as e:
            self.feed.preview(CURATOR)
        self.assertEqual(e.exception.code, "ledger_replaced")
        self.assertGreater(result["cursor_after"], 0)

    def test_holdout_and_unverified_tags_are_not_learning_sources(self):
        self.intake("CM-4480")
        self.review("CM-4480", f"Decline. {FACT_TAG} not authorized", "SYNTHETIC-OBSERVER")
        self.intake("CM-4483")
        self.review("CM-4483", f"Decline. {FACT_TAG} held-out fixture")
        self.intake("CM-4485")
        self.review("CM-4485", f"Replacement. {CONTROL_TAG} held-out fixture")
        result = self.feed.run(CURATOR)
        self.assertEqual(result["curation"]["proposals"], [])
        self.assertEqual(len(result["records"]), 2)
        self.assertFalse(any(t.get("fact_key") or t.get("counterexample_for") for t in self.store.snapshot(SHOP)["traces"]))

    def test_unavailable_memory_fails_to_review(self):
        with patch.object(self.c, "published_context", return_value={"status": "unavailable", "notes": [], "note_id": None, "version": None}):
            output = self.intake("CM-4470")
        self.assertEqual(output["route"], "human_review")
        self.assertIn("memory_unavailable", output["reasons"])
        self.assertIsNone(output["receipt_id"])

    def test_router_model_pin_even_with_memory_context(self):
        self.c.ANSWERS["CM-4470"]["model"] = "unconfigured-model"
        result = self.intake("CM-4470")
        self.assertEqual(result["route"], "human_review")
        self.assertIn("model_version_not_pinned", result["reasons"])


if __name__ == "__main__":
    unittest.main()
