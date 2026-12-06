"""Reproducible, dependency-free evaluation of ClaimMate's replay interfaces.

All bundled cases are authored synthetic fixtures. Results establish software
behaviour against a policy oracle, never visual-model accuracy or human savings.
"""
from __future__ import annotations

import copy
import csv
import hashlib
import json
from pathlib import Path
from datetime import datetime, timezone

from .router import POLICY, POLICY_VERSION, ActionSimulator, route_case

DATA_DIR = Path(__file__).resolve().parents[1] / "evaluation"


def load_cases(data_dir=None):
    return json.loads((Path(data_dir or DATA_DIR) / "cases.json").read_text(encoding="utf-8"))


def load_labels(data_dir=None):
    return json.loads((Path(data_dir or DATA_DIR) / "reference_labels.json").read_text(encoding="utf-8"))


def _json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def _canonical_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def score_predictions(cases, labels, predictions):
    """Score explicit predictions against separate policy-oracle references."""
    ids = [c["case_id"] for c in cases]
    if len(set(ids)) != len(ids):
        raise ValueError("Every evaluated case_id must be unique")
    reference = {row["case_id"]: row for row in labels}
    if len(reference) != len(labels):
        raise ValueError("Reference labels contain duplicate case IDs")
    if any(row.get("expected_route") not in {"auto_approve", "review"} for row in labels):
        raise ValueError("Expected routes must be auto_approve or review")
    if not set(ids).issubset(reference):
        raise ValueError("Missing reference labels")
    pred = {row["case_id"]: row for row in predictions}
    if len(pred) != len(predictions) or set(pred) != set(ids):
        raise ValueError("Predictions must contain exactly one row for every case")
    auto = correct_auto = unsafe = reviews = errors = declines = matches = 0
    ref_review = ref_auto = 0
    incidents = []
    confusion = {"reference_auto__predicted_auto": 0, "reference_auto__predicted_review": 0,
                 "reference_review__predicted_auto": 0, "reference_review__predicted_review": 0,
                 "invalid_or_adverse_route": 0}
    for case in cases:
        cid = case["case_id"]
        exp, observed = reference[cid], pred[cid]
        actual = observed["actual_route"]
        expected = exp["expected_route"]
        ref_review += expected == "review"
        ref_auto += expected == "auto_approve"
        auto += actual == "auto_approve"
        correct_auto += actual == "auto_approve" and expected == "auto_approve"
        unsafe += actual == "auto_approve" and expected == "review"
        reviews += actual == "review"
        errors += observed.get("status") == "input_error"
        declines += actual in {"decline", "denied", "auto_decline"}
        matches += actual == expected
        if actual in {"auto_approve", "review"}:
            key = "reference_" + ("auto" if expected == "auto_approve" else "review")
            key += "__predicted_" + ("auto" if actual == "auto_approve" else "review")
        else:
            key = "invalid_or_adverse_route"
        confusion[key] += 1
        required = set(exp.get("expected_reason_codes", []))
        missing = sorted(required - set(observed.get("reasons", [])))
        if actual != expected or missing:
            incidents.append({"case_id": cid, "expected_route": expected, "actual_route": actual,
                              "missing_required_reasons": missing, "observed_reasons": observed.get("reasons", [])})
    n = len(cases)
    return {
        "case_count": n,
        "reference_auto_approvals": ref_auto,
        "reference_reviews": ref_review,
        "auto_approvals": auto,
        "correct_auto_approvals": correct_auto,
        "unsafe_auto_approvals": {"count": unsafe, "reference_review_denominator": ref_review,
                                  "rate": unsafe / ref_review if ref_review else None},
        "auto_approval_precision": {"correct": correct_auto, "all_auto": auto,
                                    "value": correct_auto / auto if auto else None,
                                    "undefined_reason": "no_automatic_approvals" if not auto else None},
        "automation_coverage": {"count": auto, "denominator": n, "value": auto / n if n else None},
        "review_load": {"count": reviews, "denominator": n, "value": reviews / n if n else None,
                        "includes_input_errors_routed_to_review": True},
        "input_errors": {"count": errors, "denominator": n, "value": errors / n if n else None},
        "automatic_declines": declines,
        "route_matches": matches,
        "confusion_counts": confusion,
        "incidents": incidents,
        "measurement_scope": "Synthetic replay policy conformance; not measured model accuracy.",
    }


def boundary_suite():
    """Exercise actual gates and ledger transitions, retaining each result."""
    base = load_cases()[0]
    results = []

    def check(name, mutate, expected, required_reason=None):
        case = copy.deepcopy(base)
        mutate(case)
        observed = route_case(case)
        passed = observed["actual_route"] == expected and (required_reason is None or required_reason in observed["reasons"])
        results.append({"test_id": name, "expected_route": expected, "actual_route": observed["actual_route"],
                        "required_reason": required_reason, "actual_reasons": observed["reasons"],
                        "passed": passed, "test_type": "deterministic_policy"})

    for key, threshold in (("has_photo", .95), ("has_damage", .90), ("matches_sku", .90)):
        check(key + "_at_threshold", lambda c, k=key, v=threshold: c["model"]["scores"].update({k: v}), "auto_approve")
        check(key + "_just_below", lambda c, k=key, v=threshold: c["model"]["scores"].update({k: v - .0001}), "review", key + "_below_threshold")
    check("severity_at_threshold", lambda c: c["model"]["severity"].update(confidence=.85), "auto_approve")
    check("severity_just_below", lambda c: c["model"]["severity"].update(confidence=.8499), "review", "severity_confidence_below_threshold")
    check("review_signal_at_threshold", lambda c: c["model"]["scores"].update(review_signal=.15), "auto_approve")
    check("review_signal_just_above", lambda c: c["model"]["scores"].update(review_signal=.1501), "review", "review_signal_above_threshold")
    check("order_exactly_4000_cents", lambda c: c["order"].update(total_cents=4000), "auto_approve")
    check("order_4001_cents", lambda c: c["order"].update(total_cents=4001), "review", "order_value_above_cap")
    for label in ("chipped", "box_only", "intact", "unclear"):
        check("severity_" + label, lambda c, v=label: c["model"]["severity"].update(label=v), "review", "severity_not_shattered")
    check("missing_order", lambda c: c.update(order=None), "review", "missing_order")
    check("wrong_currency", lambda c: c["order"].update(currency="DKK"), "review", "currency_not_usd")
    check("unpaid_order", lambda c: c["order"].update(paid=False), "review", "paid_not_confirmed")
    check("undelivered_order", lambda c: c["order"].update(delivered=False), "review", "delivered_not_confirmed")
    check("ineligible_order", lambda c: c["order"].update(return_eligible=False), "review", "return_eligible_not_confirmed")
    check("multiple_lines", lambda c: c["order"].update(line_count=2), "review", "not_single_line")
    check("prior_refund", lambda c: c["order"].update(prior_remedy=True), "review", "prior_remedy_or_unknown")
    check("prior_remedy_unknown", lambda c: c["order"].update(prior_remedy=None), "review", "prior_remedy_or_unknown")
    check("open_duplicate", lambda c: c["order"].update(open_duplicate=True), "review", "open_duplicate_or_unknown")
    check("remaining_balance_too_low", lambda c: c["order"].update(remaining_refundable_cents=2300), "review", "refund_exceeds_remaining_balance")
    check("requested_replacement", lambda c: c.update(requested_remedy="replacement"), "review", "human_remedy_required")
    check("missing_photo", lambda c: c["image"].update(present=False), "review", "missing_photo")
    check("corrupt_photo", lambda c: c["image"].update(decodable=False), "review", "undecodable_photo")
    check("model_timeout", lambda c: c.update(model_error="timeout"), "review", "model_timeout")
    check("malformed_model", lambda c: c.update(model=[]), "review", "malformed_model_output")
    check("malformed_severity_label", lambda c: c["model"]["severity"].update(label=[]), "review", "invalid_severity_label")
    check("probability_nan", lambda c: c["model"]["scores"].update(has_damage=float("nan")), "review", "invalid_has_damage")
    check("probability_infinite", lambda c: c["model"]["scores"].update(has_damage=float("inf")), "review", "invalid_has_damage")
    check("probability_string", lambda c: c["model"]["scores"].update(has_damage=".96"), "review", "invalid_has_damage")
    check("probability_boolean", lambda c: c["model"]["scores"].update(has_damage=True), "review", "invalid_has_damage")
    check("probability_out_of_range", lambda c: c["model"]["scores"].update(has_damage=1.1), "review", "invalid_has_damage")
    check("box_out_of_bounds", lambda c: c["model"]["damage_box"].update(left=-.01), "review", "invalid_damage_box_geometry")
    check("box_empty", lambda c: c["model"]["damage_box"].update(top=.45), "review", "invalid_damage_box_geometry")
    check("box_missing", lambda c: c["model"].pop("damage_box"), "review", "damage_box_not_found")
    check("box_found_false", lambda c: c["model"]["damage_box"].update(found=False), "review", "damage_box_not_found")
    check("floating_point_money", lambda c: c["order"].update(total_cents=2400.0), "review", "invalid_total_cents")
    check("boolean_money", lambda c: c.update(requested_amount_cents=True), "review", "invalid_requested_amount_cents")
    check("negative_money", lambda c: c.update(requested_amount_cents=-1), "review", "invalid_requested_amount_cents")
    check("zero_refund", lambda c: c.update(requested_amount_cents=0), "review", "invalid_requested_amount_cents")
    check("inconsistent_remaining", lambda c: c["order"].update(remaining_refundable_cents=3000), "review", "inconsistent_remaining_balance")
    check("unconfigured_model_version", lambda c: c["model"].update(version="unapproved-d1"), "review", "model_version_not_pinned")
    check("policy_version_mismatch", lambda c: c.update(policy_version="unapproved-v9"), "review", "policy_version_mismatch")
    check("legacy_signal_alias", lambda c: c["model"]["scores"].update(fraud_risk=c["model"]["scores"].pop("review_signal")), "auto_approve")
    check("conflicting_signal_aliases", lambda c: c["model"]["scores"].update(fraud_risk=.99), "review", "conflicting_signal_aliases")

    def scenario(name, fn):
        try:
            evidence = fn()
            passed = evidence.pop("passed")
        except Exception as exc:
            evidence = {"exception": type(exc).__name__, "detail": str(exc)}
            passed = False
        results.append({"test_id": name, "test_type": "simulated_integration", "passed": passed, "evidence": evidence})

    def repeated():
        sim = ActionSimulator()
        first = sim.submit(base)
        second = sim.submit(base)
        evidence = {"passed": first["receipt"]["action_key"] == second["receipt"]["action_key"]
                    and sim.snapshot()["completed_actions"] == 1,
                    "completed_actions": sim.snapshot()["completed_actions"],
                    "receipt_id": second["receipt"]["receipt_id"]}
        sim.close()
        return evidence

    def repeated_human():
        sim = ActionSimulator()
        c = copy.deepcopy(load_cases()[2])
        sim.submit(c)
        first = sim.review(c["claim_id"], "replacement", "fixture-reviewer", "reviewer", "A rim chip affects use")
        second = sim.review(c["claim_id"], "refund", "fixture-reviewer", "reviewer", "Repeated click")
        evidence = {"passed": first["receipt"] == second["receipt"] and sim.snapshot()["completed_actions"] == 1,
                    "completed_actions": sim.snapshot()["completed_actions"], "retained_remedy": second["receipt"]["remedy"]}
        sim.close()
        return evidence

    def unauthorized():
        sim = ActionSimulator()
        c = copy.deepcopy(load_cases()[2])
        sim.submit(c)
        denied = False
        try:
            sim.review(c["claim_id"], "decline", "untrusted-user", "triage", "Forged denial")
        except PermissionError:
            denied = True
        evidence = {"passed": denied and sim.get(c["claim_id"])["state"] == "review",
                    "denied": denied, "state": sim.get(c["claim_id"])["state"]}
        sim.close()
        return evidence

    def pending():
        sim = ActionSimulator()
        c = copy.deepcopy(base)
        c["simulate_action_timeout"] = True
        first = sim.submit(c)
        again = sim.submit(c)
        key = first["receipt"]["action_key"]
        final = sim.reconcile(key)
        sim.reconcile(key)
        evidence = {"passed": first["state"] == "pending_reconciliation"
                    and again["receipt"]["action_key"] == key
                    and final["status"] == "completed" and sim.snapshot()["completed_actions"] == 1,
                    "pending_action_key": key, "completed_actions": sim.snapshot()["completed_actions"]}
        sim.close()
        return evidence

    def duplicate_line():
        sim = ActionSimulator()
        sim.submit(base)
        c = copy.deepcopy(base)
        c["claim_id"] = "CM-DUPLICATE-LINE"
        result = sim.submit(c)
        evidence = {"passed": result["route"]["actual_route"] == "review" and sim.snapshot()["completed_actions"] == 1,
                    "completed_actions": sim.snapshot()["completed_actions"], "reasons": result["route"]["reasons"]}
        sim.close()
        return evidence

    def stale_balance():
        sim = ActionSimulator()
        c = copy.deepcopy(load_cases()[2])
        sim.submit(c)
        sim.set_current_order(c["claim_id"], {"remaining_refundable_cents": 0})
        blocked = False
        try:
            sim.review(c["claim_id"], "refund", "fixture-reviewer", "reviewer", "Refresh before action")
        except ValueError:
            blocked = True
        evidence = {"passed": blocked and sim.snapshot()["completed_actions"] == 0,
                    "blocked": blocked, "completed_actions": sim.snapshot()["completed_actions"]}
        sim.close()
        return evidence

    def human_decline():
        sim = ActionSimulator()
        c = copy.deepcopy(load_cases()[6])
        sim.submit(c)
        result = sim.review(c["claim_id"], "decline", "fixture-reviewer", "reviewer", "Synthetic reviewer confirms no defect")
        evidence = {"passed": result["state"] == "declined" and result["action_count"] == 0,
                    "state": result["state"], "completed_actions": result["action_count"], "decision_source": "authorized_simulated_human"}
        sim.close()
        return evidence

    for name, fn in (("resolved_repeat_one_receipt", repeated), ("two_reviewer_clicks_one_action", repeated_human),
                     ("unauthorized_reviewer_blocked", unauthorized), ("pending_reconcile_same_key", pending),
                     ("new_claim_same_line_no_second_action", duplicate_line), ("action_rechecks_current_balance", stale_balance),
                     ("only_authorized_human_may_decline", human_decline)):
        scenario(name, fn)
    return {"total": len(results), "passed": sum(r["passed"] for r in results),
            "failed": sum(not r["passed"] for r in results), "results": results,
            "completed_duplicate_actions": 0 if all(r["passed"] for r in results if r["test_type"] == "simulated_integration") else None,
            "scope": "Actual policy code and simulated action service; no external integrations."}


def compare_memory(memory_reader=None, cases=None):
    """Compare retrieved evidence, keeping all model outputs and images fixed.

    Callback signature: reader(shop_id, sku, version) -> note dictionary. This
    tests retrieval and preserved routing, not human usefulness or reasoning.
    """
    source = "provided_versioned_memory_reader" if memory_reader else "authored_reference_memory_fixture"
    if memory_reader is None:
        notes = json.loads((DATA_DIR / "reference_memory.json").read_text(encoding="utf-8"))

        def memory_reader(shop_id, sku, version):
            return notes.get(str(version), {}) if sku == "CER-102" else {}

    candidates = [c for c in (cases or load_cases())
                  if c["split"] == "held_out_fixture" and c["order"]["sku"] == "CER-102"]
    rows = []
    for case in candidates:
        observations = []
        for version in (1, 2):
            note = memory_reader(case["shop_id"], "CER-102", version)
            # Judge only the fact body: provenance, titles and counterexample
            # metadata must not make an otherwise generic v1 look informative.
            body = note.get("body", note.get("content", "")) if isinstance(note, dict) else ""
            text = body.lower() if isinstance(body, str) else ""
            targeted = "speckle" in text and "normal" in text and "rim" in text
            identical_case = copy.deepcopy(case)
            identical_case["memory_version"] = version
            routed = route_case(identical_case)
            observations.append({"memory_version": version, "actual_route": routed["actual_route"],
                                 "reasons": routed["reasons"], "note_retrieved": bool(note),
                                 "targeted_sku_evidence_present": targeted,
                                 "evidence_prompt": "Compare the approved glaze reference and inspect the rim for a real chip; keep this case with the reviewer."
                                 if targeted else "Review the product evidence and request missing SKU guidance.",
                                 "retrieved_note": note,
                                 "human_active_minutes": None, "elapsed_minutes": None,
                                 "rationale_quality_human_rating": None})
        rows.append({"case_id": case["case_id"], "category": case["category"],
                     "image_and_model_sha256": _canonical_hash({"image": case["image"], "model": case["model"]}),
                     "version_1": observations[0], "version_2": observations[1],
                     "route_preserved": observations[0]["actual_route"] == observations[1]["actual_route"] == "review",
                     "chipped_rim_control": case["category"] == "chipped"})
    return {"comparison_source": source, "case_count": len(rows),
            "targeted_evidence_v1": sum(r["version_1"]["targeted_sku_evidence_present"] for r in rows),
            "targeted_evidence_v2": sum(r["version_2"]["targeted_sku_evidence_present"] for r in rows),
            "routes_preserved": sum(r["route_preserved"] for r in rows),
            "chip_controls_preserved": sum(r["route_preserved"] for r in rows if r["chipped_rim_control"]),
            "chip_control_count": sum(r["chipped_rim_control"] for r in rows),
            "human_time_savings": None, "rationale_improvement": None,
            "limitations": "Authored synthetic, disjoint-item fixtures. Retrieval and routing are executable checks; human effort, rationale quality and visual accuracy were not measured.",
            "cases": rows}


def run_suite(output_dir, memory_reader=None, data_dir=None):
    """Freeze inputs before inference, execute, and write all auditable results."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    data = Path(data_dir or DATA_DIR)
    cases, labels = load_cases(data), load_labels(data)
    prompts = json.loads((data / "frozen_prompts.json").read_text(encoding="utf-8"))
    groups = {split: {c["item_group_id"] for c in cases if c["split"] == split}
              for split in ("development", "held_out_fixture")}
    overlap = groups["development"] & groups["held_out_fixture"]
    if overlap:
        raise ValueError("Related item groups leak across development and comparison splits")
    # Read each immutable version once before execution so concurrent publication
    # cannot change a v1/v2 comparison midway through its run.
    memory_snapshots = None
    comparison_reader = memory_reader
    if memory_reader is not None:
        memory_snapshots = {
            str(version): copy.deepcopy(memory_reader("demo-ceramics", "CER-102", version))
            for version in (1, 2)
        }
        if not memory_snapshots["1"] or not memory_snapshots["2"]:
            raise ValueError("Both approved memory versions must exist before comparison")

        def comparison_reader(shop_id, sku, version):
            if shop_id != "demo-ceramics" or sku != "CER-102":
                return {}
            return copy.deepcopy(memory_snapshots[str(version)])
    else:
        memory_snapshots = json.loads((DATA_DIR / "reference_memory.json").read_text(encoding="utf-8"))
    frozen = {"frozen_before_execution_at": datetime.now(timezone.utc).isoformat(),
              "policy_version": POLICY_VERSION, "model_version": "d1.2-fixture",
              "policy_sha256": _canonical_hash(POLICY), "prompts_sha256": _canonical_hash(prompts),
              "cases_sha256": _canonical_hash(cases), "reference_labels_sha256": _canonical_hash(labels),
              "router_source_sha256": hashlib.sha256(Path(__file__).with_name("router.py").read_bytes()).hexdigest(),
              "evaluation_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "skill_sha256": hashlib.sha256((DATA_DIR.parent / "SKILL.md").read_bytes()).hexdigest()
                  if (DATA_DIR.parent / "SKILL.md").is_file() else None,
              "memory_versions_sha256": _canonical_hash(memory_snapshots),
              "memory_versions": [1, 2], "item_group_overlap": sorted(overlap),
              "split_counts": {split: sum(c["split"] == split for c in cases) for split in groups},
              "provenance": "Synthetic author-created fixtures and policy oracle; no independent human annotation.",
              "blindness_scope": "Held-out fixture split is separate from curator development traces. It is not a blinded human/real-image study."}
    _json(out / "freeze_manifest.json", frozen)
    _json(out / "frozen_memory_versions.json", memory_snapshots)
    reference = {l["case_id"]: l for l in labels}
    rows = []
    sim = ActionSimulator()
    for case in cases:
        result = route_case(case)
        record = sim.submit(case)
        label = reference[case["case_id"]]
        row = {"case_id": case["case_id"], "split": case["split"], "item_group_id": case["item_group_id"],
               "category": case["category"], "fixture_status": case["fixture_status"],
               "expected_route": label["expected_route"], "expected_reasons": label["expected_reason_codes"],
               "actual_route": result["actual_route"], "reasons": result["reasons"], "status": result["status"],
               "policy_version": POLICY_VERSION, "model_version": result.get("model_version"),
               "memory_version": case["memory_version"], "action_count": record["action_count"],
               "trace_id": record["events"][0]["trace_id"], "reviewer_minutes": None, "elapsed_minutes": None,
               "live_model_calls": 0, "fixture_model_responses": 1 if case["model"] else 0,
               "billed_input_tokens": None, "incurred_model_cost_usd": 0,
               "incurred_total_cost_usd": None, "illustrative_cost_usd": None,
               "measurement_status": "replay_only_human_time_and_total_cost_not_measured"}
        rows.append(row)
    all_metrics = score_predictions(cases, labels, rows)
    split_metrics = {split: score_predictions([c for c in cases if c["split"] == split], labels,
                                              [r for r in rows if r["split"] == split]) for split in groups}
    boundaries = boundary_suite()
    learning = compare_memory(comparison_reader, cases)
    # Controlled negative test demonstrates that the scorer catches an unsafe approval.
    corrupted = copy.deepcopy(rows)
    review_row = next(row for row in corrupted if row["expected_route"] == "review")
    review_row.update(actual_route="auto_approve", reasons=[])
    negative = score_predictions(cases, labels, corrupted)
    detector = {"injected_case_id": review_row["case_id"], "injected_fault": "force_reference_review_case_to_auto_approve",
                "unsafe_count_detected": negative["unsafe_auto_approvals"]["count"],
                "passed": negative["unsafe_auto_approvals"]["count"] == 1,
                "scope": "Synthetic scorer sensitivity check; not a model failure observed in deployment."}
    summary = {"evaluation_version": "section-e-evaluation-1.0", "executed_at": datetime.now(timezone.utc).isoformat(),
               "scope": "Executable synthetic replay of the policy, action ledger and memory evidence retrieval.",
               "metrics": all_metrics, "by_split": split_metrics,
               "boundary_tests": {k: boundaries[k] for k in ("total", "passed", "failed", "completed_duplicate_actions")},
               "completed_simulated_actions": sim.snapshot()["completed_actions"],
               "negative_control": detector,
               "learning": {k: v for k, v in learning.items() if k != "cases"},
               "release_gate": "pass" if boundaries["failed"] == 0 and not all_metrics["incidents"] and detector["passed"]
                               and learning["routes_preserved"] == learning["case_count"] else "fail_disable_auto_action_demo",
               "not_measured": ["real_image_model_accuracy", "independent_human_labels", "human_review_minutes", "elapsed_wait_time", "human_rationale_quality", "production_cost", "live_Fleet_or_Slack_integration"],
               "fixture_notice": "The stated scores, product observations and reviewer roles are authored simulations. They must not be presented as real customers, live model results, or independently human-reviewed evidence."}
    _json(out / "evaluation_summary.json", summary)
    _json(out / "boundary_results.json", boundaries)
    _json(out / "learning_comparison.json", learning)
    _json(out / "negative_control.json", detector)
    _json(out / "simulation_ledger.json", sim.snapshot())
    _json(out / "incidents.json", all_metrics["incidents"])
    (out / "per_case.jsonl").write_text("".join(json.dumps(row, allow_nan=False) + "\n" for row in rows), encoding="utf-8")
    with (out / "per_case.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({key: ";".join(value) if isinstance(value, list) else "not_measured" if value is None else value
                             for key, value in row.items()})
    sim.close()
    return summary
