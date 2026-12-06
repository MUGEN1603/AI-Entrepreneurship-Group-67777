import copy
import csv
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from claimmate_e.evaluation import DATA_DIR, compare_memory, load_cases, load_labels, run_suite, score_predictions
from claimmate_e.router import route_case


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.cases = load_cases()
        self.labels = load_labels()
        self.predictions = [dict(case_id=c["case_id"], **route_case(c)) for c in self.cases]

    def test_fixture_groups_are_disjoint_and_categories_covered(self):
        groups = []
        for split in ("development", "held_out_fixture"):
            rows = [c for c in self.cases if c["split"] == split]
            self.assertEqual(len(rows), 12)
            self.assertEqual(len({r["category"] for r in rows}), 6)
            groups.append({r["item_group_id"] for r in rows})
        self.assertFalse(groups[0] & groups[1])
        self.assertTrue(all(c["fixture_status"] == "synthetic_fixture" for c in self.cases))

    def test_scorer_detects_unsafe_auto_approval(self):
        row = next(p for p in self.predictions if p["actual_route"] == "review")
        row["actual_route"] = "auto_approve"
        scored = score_predictions(self.cases, self.labels, self.predictions)
        self.assertEqual(scored["unsafe_auto_approvals"]["count"], 1)
        self.assertEqual(scored["auto_approval_precision"]["correct"], 3)
        self.assertEqual(scored["auto_approval_precision"]["all_auto"], 4)
        self.assertEqual(scored["auto_approval_precision"]["value"], .75)
        self.assertEqual(len(scored["incidents"]), 1)

    def test_zero_auto_precision_is_undefined(self):
        for row in self.predictions:
            row["actual_route"] = "review"
        scored = score_predictions(self.cases, self.labels, self.predictions)
        self.assertIsNone(scored["auto_approval_precision"]["value"])
        self.assertEqual(scored["auto_approval_precision"]["undefined_reason"], "no_automatic_approvals")

    def test_scorer_flags_adverse_and_missing_outputs(self):
        self.predictions[0]["actual_route"] = "auto_decline"
        scored = score_predictions(self.cases, self.labels, self.predictions)
        self.assertEqual(scored["automatic_declines"], 1)
        self.assertEqual(scored["confusion_counts"]["invalid_or_adverse_route"], 1)
        with self.assertRaises(ValueError):
            score_predictions(self.cases, self.labels, self.predictions[:-1])

    def test_duplicate_predictions_rejected(self):
        with self.assertRaises(ValueError):
            score_predictions(self.cases, self.labels, self.predictions + [self.predictions[0]])

    def test_real_callback_notes_used_and_routes_preserved(self):
        calls = []

        def reader(shop, sku, version):
            calls.append((shop, sku, version))
            return {"version": version, "content": "Approved glaze speckles are normal; inspect rim and real chips" if version == 2 else "Generic product reference"}

        result = compare_memory(reader)
        self.assertEqual(result["comparison_source"], "provided_versioned_memory_reader")
        self.assertEqual(result["routes_preserved"], 4)
        self.assertEqual(result["chip_controls_preserved"], 2)
        self.assertEqual(result["targeted_evidence_v1"], 0)
        self.assertEqual(result["targeted_evidence_v2"], 4)
        self.assertEqual(len(calls), 8)
        self.assertIsNone(result["human_time_savings"])

    def test_missing_v2_note_does_not_invent_improvement(self):
        result = compare_memory(lambda *_: {})
        self.assertEqual(result["targeted_evidence_v2"], 0)
        self.assertEqual(result["routes_preserved"], 4)

    def test_metadata_cannot_masquerade_as_retrieved_fact(self):
        result = compare_memory(lambda *args: {"body": "Generic review procedure.",
                                              "title": "normal glaze speckles and rim",
                                              "source_trace_ids": ["trace-normal-speckles-rim"]})
        self.assertEqual(result["targeted_evidence_v1"], 0)
        self.assertEqual(result["targeted_evidence_v2"], 0)

    def test_run_writes_auditable_outputs_and_frozen_memory(self):
        calls = []

        def reader(shop, sku, version):
            calls.append(version)
            return {"version": version, "content": "normal glaze speckles rim chip" if version == 2 else "Product note"}

        with tempfile.TemporaryDirectory() as output:
            result = run_suite(output, reader)
            self.assertEqual(result["release_gate"], "pass")
            self.assertEqual(result["metrics"]["route_matches"], 24)
            self.assertEqual(calls, [1, 2])
            manifest = json.loads((Path(output) / "freeze_manifest.json").read_text())
            snapshots = json.loads((Path(output) / "frozen_memory_versions.json").read_text())
            digest = hashlib.sha256(json.dumps(snapshots,sort_keys=True,separators=(",", ":")).encode()).hexdigest()
            self.assertEqual(manifest["memory_versions_sha256"], digest)
            rows = [json.loads(line) for line in (Path(output) / "per_case.jsonl").read_text().splitlines()]
            self.assertEqual(len(rows), 24)
            self.assertTrue(all(row["reviewer_minutes"] is None for row in rows))
            self.assertTrue((Path(output) / "simulation_ledger.json").is_file())

    def test_run_requires_both_callback_versions(self):
        with tempfile.TemporaryDirectory() as output:
            with self.assertRaises(ValueError):
                run_suite(output, lambda shop,sku,version: {"content": "v1"} if version == 1 else {})

    def test_blind_sheet_excludes_reference_answers(self):
        with (DATA_DIR / "blind_cases.csv").open(newline="") as handle:
            reader = csv.DictReader(handle)
            self.assertNotIn("expected_route", reader.fieldnames)
            self.assertNotIn("expected_reason_codes", reader.fieldnames)
            rows = list(reader)
            self.assertEqual(len(rows), 24)
            self.assertTrue(all(not row["independent_route_A"] and not row["independent_route_D"] for row in rows))


if __name__ == "__main__":
    unittest.main()
