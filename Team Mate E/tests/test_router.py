import copy
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

from claimmate_e.evaluation import boundary_suite, load_cases
from claimmate_e.router import ActionSimulator, route_case


class RouterTests(unittest.TestCase):
    def setUp(self):
        self.case = copy.deepcopy(load_cases()[0])

    def test_complete_boundary_and_integration_suite(self):
        result = boundary_suite()
        failures = [r for r in result["results"] if not r["passed"]]
        self.assertEqual(failures, [])
        self.assertGreaterEqual(result["total"], 50)

    def test_all_failed_reasons_are_retained(self):
        self.case["order"]["currency"] = "EUR"
        self.case["order"]["total_cents"] = 5000
        self.case["model"]["scores"]["has_damage"] = .2
        result = route_case(self.case)
        self.assertEqual(result["actual_route"], "review")
        self.assertTrue({"currency_not_usd", "order_value_above_cap", "has_damage_below_threshold"}.issubset(result["reasons"]))

    def test_malformed_case_fails_closed(self):
        self.assertEqual(route_case(None)["actual_route"], "review")
        self.assertEqual(route_case({})["actual_route"], "review")

    def test_auto_denial_never_generated(self):
        for case in load_cases():
            result = route_case(case)
            self.assertIn(result["actual_route"], {"review", "auto_approve"})
            self.assertIs(result["automatic_decline"], False)

    def test_persistent_replay_returns_original_receipt(self):
        with tempfile.TemporaryDirectory() as root:
            first = ActionSimulator(root)
            result = first.submit(self.case)
            first.close()
            second = ActionSimulator(root)
            replay = second.submit(self.case)
            self.assertEqual(result["receipt"], replay["receipt"])
            self.assertEqual(second.snapshot()["completed_actions"], 1)
            self.assertGreater(len(replay["events"]), len(result["events"]))
            second.close()

    def test_concurrent_duplicate_submissions_only_one_action(self):
        sim = ActionSimulator()
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: sim.submit(self.case), range(16)))
        self.assertEqual(len({r["receipt"]["action_key"] for r in results}), 1)
        self.assertEqual(sim.snapshot()["completed_actions"], 1)
        sim.close()

    def test_separate_instances_serialize_duplicate_submissions(self):
        with tempfile.TemporaryDirectory() as root:
            instances = [ActionSimulator(root) for _ in range(8)]
            with ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(lambda sim: sim.submit(self.case), instances))
            self.assertEqual(len({r["receipt"]["action_key"] for r in results}), 1)
            self.assertEqual(instances[0].snapshot()["completed_actions"], 1)
            for sim in instances:
                sim.close()

    def test_same_claim_cannot_be_rebound_to_another_order(self):
        sim = ActionSimulator()
        sim.submit(self.case)
        changed = copy.deepcopy(self.case)
        changed["order"]["order_id"] = "DIFFERENT-ORDER"
        with self.assertRaises(ValueError):
            sim.submit(changed)
        self.assertEqual(sim.snapshot()["completed_actions"], 1)
        sim.close()

    def test_shared_database_operations_enforce_bound_shop(self):
        with tempfile.TemporaryDirectory() as root:
            first = ActionSimulator(root)
            other = ActionSimulator(root, shop_id="other-shop")
            self.case["simulate_action_timeout"] = True
            pending = first.submit(self.case)
            with self.assertRaises(PermissionError):
                other.get(self.case["claim_id"])
            with self.assertRaises(PermissionError):
                other.review(self.case["claim_id"], "refund", "other-reviewer", "reviewer", "Wrong tenant")
            with self.assertRaises(PermissionError):
                other.reconcile(pending["receipt"]["action_key"])
            with self.assertRaises(PermissionError):
                other.set_current_order(self.case["claim_id"], {"remaining_refundable_cents": 0})
            self.assertEqual(other.snapshot()["claims"], [])
            self.assertEqual(other.snapshot()["pending_actions"], 0)
            self.assertEqual(first.snapshot()["pending_actions"], 1)
            first.close()
            other.close()

    def test_stale_action_facts_block_action_and_preserve_attempt(self):
        for update in ({"remaining_refundable_cents": 0}, {"currency": "EUR"},
                       {"return_eligible": False}, {"paid_cents": "2800"},
                       {"open_duplicate": True}):
            with self.subTest(update=update):
                sim = ActionSimulator()
                case = copy.deepcopy(load_cases()[2])
                sim.submit(case)
                sim.set_current_order(case["claim_id"], update)
                with self.assertRaises(ValueError):
                    sim.review(case["claim_id"], "refund", "fixture-reviewer", "reviewer", "Fresh facts required")
                record = sim.get(case["claim_id"])
                self.assertEqual(record["action_count"], 0)
                self.assertEqual(record["state"], "review")
                self.assertIn("action_blocked", [e["event"] for e in record["events"]])
                sim.close()

    def test_nonfinite_model_value_kept_as_invalid_evidence(self):
        sim = ActionSimulator()
        self.case["model"]["scores"]["has_damage"] = float("nan")
        record = sim.submit(self.case)
        self.assertEqual(record["state"], "review")
        self.assertIn("invalid_has_damage", record["route"]["reasons"])
        self.assertEqual(record["case"]["model"]["scores"]["has_damage"], {"invalid_non_finite_number": "nan"})
        sim.close()

    def test_second_claim_reuses_existing_receipt_on_human_retry(self):
        sim = ActionSimulator()
        first = sim.submit(self.case)
        changed = copy.deepcopy(self.case)
        changed["claim_id"] = "CM-ALIAS"
        sim.submit(changed)
        result = sim.review(changed["claim_id"], "refund", "fixture-reviewer", "reviewer", "Reopen existing order-line remedy")
        self.assertEqual(result["receipt"], first["receipt"])
        self.assertEqual(result["state"], "completed")
        self.assertEqual(sim.snapshot()["completed_actions"], 1)
        sim.close()

    def test_uncertain_reconciliation_never_creates_negative_balance_or_new_action(self):
        sim = ActionSimulator()
        self.case["simulate_action_timeout"] = True
        pending = sim.submit(self.case)
        key = pending["receipt"]["action_key"]
        sim.set_current_order(self.case["claim_id"], {"remaining_refundable_cents": 0})
        with self.assertRaises(ValueError):
            sim.reconcile(key)
        self.assertEqual(sim.get(self.case["claim_id"])["state"], "pending_reconciliation")
        self.assertEqual(sim.snapshot()["completed_actions"], 0)
        self.assertEqual(sim.snapshot()["pending_actions"], 1)
        sim.set_current_order(self.case["claim_id"], {"remaining_refundable_cents": 2400})
        receipt = sim.reconcile(key)
        self.assertEqual(receipt["action_key"], key)
        self.assertEqual(sim.snapshot()["completed_actions"], 1)
        sim.close()

    def test_request_evidence_then_resolve(self):
        sim = ActionSimulator()
        case = copy.deepcopy(load_cases()[2])
        sim.submit(case)
        waiting = sim.review(case["claim_id"], "request_evidence", "fixture-reviewer", "reviewer", "Need a clearer rim photograph")
        self.assertEqual(waiting["state"], "awaiting_evidence")
        resolved = sim.review(case["claim_id"], "replacement", "fixture-reviewer", "reviewer", "Rim chip verified in this fixture")
        self.assertEqual(resolved["state"], "completed")
        self.assertEqual(resolved["receipt"]["remedy"], "replacement")
        sim.close()

    def test_authorized_decline_requires_reason(self):
        sim = ActionSimulator()
        case = load_cases()[2]
        sim.submit(case)
        with self.assertRaises(ValueError):
            sim.review(case["claim_id"], "decline", "fixture-reviewer", "reviewer", " ")
        self.assertEqual(sim.get(case["claim_id"])["state"], "review")
        sim.close()

    def test_cross_shop_duplicate_claim_id_is_blocked(self):
        sim = ActionSimulator()
        sim.submit(self.case)
        other = copy.deepcopy(self.case)
        other["shop_id"] = "other-shop"
        with self.assertRaises(PermissionError):
            sim.submit(other)
        self.assertEqual(sim.snapshot()["completed_actions"], 1)
        sim.close()


if __name__ == "__main__":
    unittest.main()
