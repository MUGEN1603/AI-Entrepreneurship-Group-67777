"""Focused checks of the completed memory-to-evaluation demonstration."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from claimmate_e.demo import NOTE, SHOP, run_demo
from claimmate_e.memory import MemoryStore, Principal


class CompletedDemoIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="claimmate-integration-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.data = self.root / "state"
        self.output = self.root / "evidence"

    def read_json(self, relative):
        return json.loads((self.output / relative).read_text(encoding="utf-8"))

    def test_repeat_retains_demonstration_evidence_without_duplicate_revisions(self):
        first = run_demo(self.data, self.output)
        before = MemoryStore(self.data).snapshot(SHOP)
        second = run_demo(self.data, self.output)
        after = MemoryStore(self.data).snapshot(SHOP)

        required_evidence = {"curator_result", "curator_publish_attempt", "publication_replay_idempotent",
                             "source_trace_ids", "counterexample_trace_id", "salient_success_trace_id",
                             "baseline", "approved", "diff", "rollback", "provenance"}
        for result in (first, second):
            self.assertTrue(required_evidence.issubset(result["demo"]))
            self.assertEqual(result["summary"]["release_gate"], "pass")
            self.assertTrue(result["demo"]["publication_replay_idempotent"])
            self.assertTrue(result["demo"]["curator_publish_attempt"]["rejected"])
            self.assertEqual(result["demo"]["curator_publish_attempt"]["code"], "forbidden")
            self.assertEqual(result["demo"]["provenance"], "synthetic_replay")
        self.assertEqual(before, after)
        self.assertEqual(len(after["revisions"]), 2)
        self.assertTrue(required_evidence.issubset(self.read_json("demo.json")))
        self.assertEqual(first["demo"]["approved"]["content_sha256"], second["demo"]["approved"]["content_sha256"])

    def test_actual_memory_callback_is_frozen_and_rollback_only_changes_private_copy(self):
        result = run_demo(self.data, self.output)
        frozen = self.read_json("evaluation/frozen_memory_versions.json")
        comparison = self.read_json("evaluation/learning_comparison.json")
        original = MemoryStore(self.data).snapshot(SHOP)
        rollback = self.read_json("rollback_snapshot.json")

        self.assertEqual(comparison["comparison_source"], "provided_versioned_memory_reader")
        for version in (1, 2):
            actual = next(note for note in original["revisions"] if note["version"] == version)
            self.assertEqual(frozen[str(version)], actual)
            self.assertEqual(actual["note_id"], NOTE)
            self.assertEqual(actual["provenance"], ["synthetic"])
            self.assertEqual(actual["source_trace_ids"], ["T-GLAZE-1", "T-GLAZE-2"])
            for case in comparison["cases"]:
                self.assertEqual(case[f"version_{version}"]["retrieved_note"], actual)
                self.assertEqual(case[f"version_{version}"]["actual_route"], "review")

        self.assertEqual(comparison["targeted_evidence_v1"], 0)
        self.assertEqual(comparison["targeted_evidence_v2"], comparison["case_count"])
        self.assertGreater(comparison["chip_control_count"], 0)
        self.assertEqual(comparison["chip_controls_preserved"], comparison["chip_control_count"])
        self.assertEqual(original["notes"][0]["version"], 2)
        self.assertEqual(len(original["revisions"]), 2)
        self.assertEqual(rollback["notes"][0]["version"], 3)
        self.assertEqual(rollback["notes"][0]["restored_from_version"], 1)
        self.assertEqual(rollback["notes"][0]["body"], frozen["1"]["body"])
        self.assertTrue(result["demo"]["rollback"]["passed"])
        self.assertIn("independent_human_labels", result["summary"]["not_measured"])
        self.assertIn("human_review_minutes", result["summary"]["not_measured"])

    def test_replay_after_a_rollback_preserves_the_actual_store_head(self):
        run_demo(self.data, self.output)
        store = MemoryStore(self.data)
        store.dispatch(Principal("authorized-demo-lead", "support_lead", SHOP), "rollback", {
            "note_id": NOTE, "target_version": 1, "expected_version": 2,
            "reason": "Exercise replay after an actual authorized rollback."})
        result = run_demo(self.data, self.output)
        self.assertEqual(MemoryStore(self.data).snapshot(SHOP)["notes"][0]["version"], 3)
        self.assertEqual(result["demo"]["rollback"]["new_audited_version"], 4)
        self.assertTrue(result["demo"]["rollback"]["original_store_unchanged"])
        self.assertEqual(result["summary"]["release_gate"], "pass")


if __name__ == "__main__":
    unittest.main()
