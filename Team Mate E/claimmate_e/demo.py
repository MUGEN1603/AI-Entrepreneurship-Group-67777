"""Build the completed, trace-backed synthetic memory demonstration."""
from __future__ import annotations

from contextlib import closing
import difflib
import json
from pathlib import Path
import sqlite3
import tempfile

from .memory import MemoryStore, Principal, MemoryOperationError
from .evaluation import run_suite, load_cases
from .router import route_case, POLICY_VERSION

SHOP = "demo-ceramics"
SKU = "CER-102"
NOTE = "CER-102-visual-reference"


def write_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def seed_memory(root: Path) -> tuple[MemoryStore, dict]:
    """Idempotently create the fixed demo, with synthetic actors explicitly named."""
    store = MemoryStore(root)
    snapshot = store.snapshot(SHOP)
    if snapshot["notes"]:
        if any(n["note_id"] == NOTE and n["version"] >= 2 for n in snapshot["notes"]):
            curator = Principal("demo-nightly-curator", "curator", SHOP)
            lead = Principal("demo-support-lead", "support_lead", SHOP)
            approval = {"proposal_id": "PROP-CER-102-V2", "expected_version": 1,
                        "approval_reason": "Synthetic replay of the previously recorded publication."}
            try:
                store.dispatch(curator, "publish", approval)
                raise AssertionError("A curator published a proposal")
            except MemoryOperationError as exc:
                rejection = {"operation": "publish", "actor": curator.actor_id, "rejected": True,
                             "code": exc.code, "reason": str(exc)}
            replayed = store.dispatch(lead, "publish", approval)
            proposals = [p for p in snapshot["proposals"] if p["proposal_id"] == "PROP-CER-102-V2"]
            return store, {"already_seeded": True, "provenance": "synthetic_replay",
                           "curator_result": {"algorithm": "deterministic-reviewed-fact-grouping/v1", "proposals": proposals},
                           "curator_publish_attempt": rejection,
                           "publication_replay_idempotent": replayed["idempotent"],
                           "source_trace_ids": ["T-GLAZE-1", "T-GLAZE-2"],
                           "counterexample_trace_id": "T-RIM-1", "salient_success_trace_id": "T-CLEAR-1"}
        raise ValueError("The demo path contains an incomplete or different memory. Choose a fresh data directory.")
    reviewer = Principal("demo-reviewer-D", "reviewer", SHOP)
    curator = Principal("demo-nightly-curator", "curator", SHOP)
    lead = Principal("demo-support-lead", "support_lead", SHOP)
    triage = Principal("demo-triage", "triage", SHOP)
    fact = ("Small dark speckles beneath the intact blue glaze of CER-102, when consistent with the "
            "approved product reference, are normal decoration. This does not cover missing material, "
            "a sharp or broken rim, cracks, leaks, exposed ceramic or unclear photographs.")
    common = {"sku": SKU, "provenance": "synthetic", "policy_version": POLICY_VERSION,
              "model_version": "d1.2-fixture", "memory_version": 1,
              "source_ref": "synthetic://CER-102-product-reference",
              "fact_key": "glaze_speckles", "fact_value": "normal", "fact_statement": fact,
              "occurred_at": "2026-12-05T09:00:00Z"}
    traces = [
        {**common, "trace_id": "T-GLAZE-1", "claim_id": "CM-D07", "kind": "override",
         "image_ref": "synthetic://CM-D07",
         "summary": "Synthetic reviewer corrects the interpretation of dark glaze speckles using the authored product reference; no chip is visible, and the remedy stays with the human reviewer."},
        {**common, "trace_id": "T-GLAZE-2", "claim_id": "CM-D08", "kind": "success",
         "image_ref": "synthetic://CM-D08",
         "summary": "A second distinct synthetic CER-102 case is successfully reviewed against the product reference: dark speckles alone match the normal finish. Rim inspection is preserved."},
        {"trace_id": "T-RIM-1", "claim_id": "CM-D03", "sku": SKU, "kind": "counterexample",
         "provenance": "synthetic", "counterexample_for": "glaze_speckles", "image_ref": "synthetic://CM-D03",
         "model_version": "d1.2-fixture", "policy_version": POLICY_VERSION, "memory_version": 1,
         "source_ref": "evaluation/cases.json#CM-D03", "occurred_at": "2026-12-05T09:00:00Z",
         "summary": "Synthetic $28 chipped-rim claim: missing material at the rim is genuine physical damage. The simulated reviewer chooses replacement because the chip affects use; preserve human review."},
        {"trace_id": "T-CLEAR-1", "claim_id": "CM-D01", "sku": "CER-101", "kind": "success",
         "provenance": "synthetic", "image_ref": "synthetic://CM-D01", "model_version": "d1.2-fixture",
         "policy_version": POLICY_VERSION, "memory_version": 1, "source_ref": "evaluation/cases.json#CM-D01",
         "occurred_at": "2026-12-05T09:00:00Z",
         "summary": "Informative successful approval retained: a clear $24 shattered CER-101 cup passes every gate and the reference simulator issues one refund. This separate SKU is not evidence for the CER-102 glaze fact."},
    ]
    for trace in traces:
        store.dispatch(reviewer, "trace_append", trace)
    v1_payload = {
        "proposal_id": "PROP-CER-102-V1", "note_id": NOTE, "sku": SKU, "base_version": 0,
        "kind": "sku_fact", "title": "CER-102 product inspection reference",
        "body": "No product-specific finish guidance has been established. Inspect the rim and body and retain human review when the evidence is uncertain.",
        "source_trace_ids": ["T-GLAZE-1", "T-GLAZE-2"], "counterexample_trace_ids": ["T-RIM-1"],
        "example": "The two development cases require a product reference to interpret the surface marks.",
        "counterexample": "Missing material at the rim is physical damage requiring human review.",
        "reason": "Publish the generic baseline before consolidating the product-specific observations.",
        "effective_at": "2026-12-05T00:00:00Z",
    }
    store.dispatch(curator, "propose", v1_payload)
    baseline = store.dispatch(lead, "publish", {"proposal_id": "PROP-CER-102-V1", "expected_version": 0,
        "approval_reason": "Synthetic lead approval of the generic baseline; no policy change."})["note"]
    store.dispatch(triage, "flag", {"flag_id": "FLAG-CER-102-GLAZE", "sku": SKU,
        "summary": "Two distinct reviewed surface-mark cases need a scoped reference, while real rim damage must remain visible.",
        "trace_ids": ["T-GLAZE-1", "T-GLAZE-2", "T-RIM-1"]})
    proposed = store.dispatch(curator, "curate", {"sku": SKU, "note_id": NOTE,
                                                "proposal_id": "PROP-CER-102-V2"})
    if len(proposed["proposals"]) != 1:
        raise AssertionError("Expected exactly one trace-backed curator proposal")
    approval = {"proposal_id": "PROP-CER-102-V2", "expected_version": 1,
                "approval_reason": "Synthetic support lead verifies the authored product reference, both development precedents and the real-chip control. Publish a factual SKU note only."}
    rejection = {}
    try:
        store.dispatch(curator, "publish", approval)
        raise AssertionError("A curator published its own proposal")
    except MemoryOperationError as exc:
        rejection = {"operation": "publish", "actor": curator.actor_id, "rejected": True,
                     "code": exc.code, "reason": str(exc)}
    published = store.dispatch(lead, "publish", approval)["note"]
    replayed = store.dispatch(lead, "publish", approval)
    if not replayed["idempotent"] or replayed["note"]["version"] != 2:
        raise AssertionError("Publication replay did not return the same revision")
    return store, {"provenance": "synthetic_replay", "baseline": baseline,
                   "curator_result": proposed, "curator_publish_attempt": rejection,
                   "approved": published, "publication_replay_idempotent": True,
                   "source_trace_ids": ["T-GLAZE-1", "T-GLAZE-2"],
                   "counterexample_trace_id": "T-RIM-1", "salient_success_trace_id": "T-CLEAR-1"}


def memory_reader(store: MemoryStore):
    def read(shop_id: str, sku: str, version: int):
        result = store.dispatch(Principal("demo-evaluator", "evaluator", shop_id), "read",
                                {"sku": sku, "note_id": NOTE, "version": version})
        return result["notes"][0] if result["notes"] else {}
    return read


def run_demo(data_dir: Path, output_dir: Path) -> dict:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    store, demo = seed_memory(Path(data_dir))
    snapshot = store.snapshot(SHOP)
    original_version = next(note["version"] for note in snapshot["notes"] if note["note_id"] == NOTE)
    read = memory_reader(store)
    v1, v2 = read(SHOP, SKU, 1), read(SHOP, SKU, 2)
    write_json(out / "memory_snapshot.json", snapshot)
    write_json(out / "memory_v1.json", v1)
    write_json(out / "memory_v2.json", v2)
    diff = "\n".join(difflib.unified_diff(v1["body"].splitlines(), v2["body"].splitlines(),
                                          fromfile="CER-102-v1", tofile="CER-102-v2", lineterm="")) + "\n"
    (out / "memory_change.diff").write_text(diff, encoding="utf-8")
    demo.update({"baseline": v1, "approved": v2, "diff": diff,
                 "runtime_policy_changed": False,
                 "product_reference_provenance": "Authored synthetic reference, not merchant-supplied evidence.",
                 "note_id": NOTE, "shop_id": SHOP, "sku": SKU})
    # Verify a real rollback on a private copy, retaining the release's v2 state.
    with tempfile.TemporaryDirectory(prefix="claimmate-rollback-") as temp:
        rollback_store = MemoryStore(temp)
        with closing(sqlite3.connect(store.db_path)) as source, closing(sqlite3.connect(rollback_store.db_path)) as destination:
            source.backup(destination)
        rollback = rollback_store.dispatch(Principal("demo-support-lead", "support_lead", SHOP), "rollback", {
            "note_id": NOTE, "target_version": 1, "expected_version": original_version,
            "reason": "Synthetic rollback rehearsal: restore generic evidence and rerun the rim-chip control.",
            "rollback_id": "ROLLBACK-REHEARSAL-1"})
        restored = rollback_store.dispatch(Principal("demo-triage", "triage", SHOP), "read", {"sku": SKU})["notes"][0]
        controls = [route_case(c) for c in load_cases() if c["split"] == "held_out_fixture" and c["order"]["sku"] == SKU]
        validation = {"restored_from_version": restored["restored_from_version"],
                      "new_audited_version": restored["version"],
                      "baseline_content_restored": restored["body"] == v1["body"],
                      "review_routes_preserved": sum(c["actual_route"] == "review" for c in controls),
                      "control_count": len(controls), "original_version": original_version,
                      "original_store_unchanged": store.snapshot(SHOP)["notes"][0]["version"] == original_version,
                      "passed": restored["body"] == v1["body"] and all(c["actual_route"] == "review" for c in controls)}
        write_json(out / "rollback_snapshot.json", rollback_store.snapshot(SHOP))
        write_json(out / "rollback_validation.json", validation)
        demo["rollback"] = validation
    write_json(out / "demo.json", demo)
    summary = run_suite(out / "evaluation", memory_reader=read)
    write_json(out / "demo_summary.json", {"evaluation": summary, "rollback": demo["rollback"],
                                           "memory_revisions": len(snapshot["revisions"])})
    return {"summary": summary, "demo": demo, "memory": snapshot}

