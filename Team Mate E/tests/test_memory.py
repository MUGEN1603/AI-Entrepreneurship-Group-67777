"""Behavioral checks for the memory publication and replay boundary."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import unittest

from claimmate_e.memory import MemoryOperationError, MemoryStore, Principal


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = MemoryStore(self.tmp.name)
        self.reviewer = Principal("reviewer-D", "reviewer", "demo-ceramics")
        self.curator = Principal("curator-E", "curator", "demo-ceramics")
        self.lead = Principal("lead-D", "support_lead", "demo-ceramics")
        self.owner = Principal("owner-A", "shop_owner", "demo-ceramics")
        self.triage = Principal("triage-B", "triage", "demo-ceramics")
        self.other = Principal("other-lead", "support_lead", "other-shop")
        self.seed()

    def seed(self):
        fact = "Dark speckles on CER-102 match the merchant reference and are normal decoration."
        self.traces = [
            {"trace_id": "T-GLAZE-1", "claim_id": "C-GLAZE-1", "sku": "CER-102", "kind": "override",
             "provenance": "synthetic", "summary": "The reviewer checked the shop reference and recorded normal glaze.",
             "fact_key": "glaze_speckles", "fact_value": "normal", "fact_statement": fact,
             "image_ref": "fixture:glaze-one", "policy_version": "policy-v1"},
            {"trace_id": "T-GLAZE-2", "claim_id": "C-GLAZE-2", "sku": "CER-102", "kind": "success",
             "provenance": "synthetic", "summary": "A second reviewer successfully recognized the same decoration.",
             "fact_key": "glaze_speckles", "fact_value": "normal", "fact_statement": fact,
             "image_ref": "fixture:glaze-two", "policy_version": "policy-v1"},
            {"trace_id": "T-RIM-1", "claim_id": "C-RIM-1", "sku": "CER-102", "kind": "counterexample",
             "provenance": "synthetic", "summary": "A missing chip on the rim is real damage and stays with a reviewer.",
             "counterexample_for": "glaze_speckles", "image_ref": "fixture:rim-chip"},
        ]
        for trace in self.traces:
            self.store.dispatch(self.reviewer, "trace_append", trace)

    def payload(self, proposal_id="P-V1", version=0, **updates):
        result = {"proposal_id": proposal_id, "note_id": "CER-102-visual-reference", "sku": "CER-102",
                  "base_version": version, "kind": "sku_fact", "title": "CER-102 visual reference",
                  "body": "Inspect the item and its rim. No product-specific glaze reference is available yet.",
                  "source_trace_ids": ["T-GLAZE-1", "T-GLAZE-2"], "counterexample_trace_ids": ["T-RIM-1"],
                  "example": "Two separately reviewed ceramic cups.",
                  "counterexample": "The real rim chip remains evidence of damage.",
                  "reason": "Keep the scope narrow and preserve human authority."}
        result.update(updates)
        return result

    def publish(self, payload=None, principal=None):
        data = payload or self.payload()
        self.store.dispatch(self.curator, "propose", data)
        return self.store.dispatch(principal or self.lead, "publish", {
            "proposal_id": data["proposal_id"], "expected_version": data["base_version"],
            "approval_reason": "Checked the product reference and distinct rim-chip control."})["note"]

    def assert_rejected(self, code, principal, operation, payload):
        with self.assertRaises(MemoryOperationError) as caught:
            self.store.dispatch(principal, operation, payload)
        self.assertEqual(caught.exception.code, code)

    def test_pending_proposal_is_not_published_memory(self):
        self.store.dispatch(self.curator, "propose", self.payload())
        self.assertEqual(self.store.dispatch(self.triage, "read", {"sku": "CER-102"})["notes"], [])
        self.assertEqual(self.store.snapshot("demo-ceramics")["proposals"][0]["status"], "pending_approval")

    def test_publication_preserves_success_override_and_counterexample(self):
        note = self.publish()
        self.assertEqual(note["source_kinds"], ["override", "success"])
        self.assertEqual(note["counterexample_trace_ids"], ["T-RIM-1"])
        self.assertEqual(note["approved_by"], "lead-D")
        self.assertEqual(note["provenance"], ["synthetic"])
        self.assertEqual(note["authority"], "evidence_only")
        self.assertFalse(note["runtime_policy_changed"])

    def test_curator_cannot_publish(self):
        self.store.dispatch(self.curator, "propose", self.payload())
        self.assert_rejected("forbidden", self.curator, "publish", {
            "proposal_id": "P-V1", "expected_version": 0, "approval_reason": "Self approval."})

    def test_reviewer_flags_but_cannot_propose(self):
        result = self.store.dispatch(self.reviewer, "flag", {
            "flag_id": "F-1", "sku": "CER-102", "summary": "Repeated glaze confusion.", "trace_ids": ["T-GLAZE-1"]})
        self.assertEqual(result["flag"]["created_by"], "reviewer-D")
        self.assert_rejected("forbidden", self.reviewer, "propose", self.payload())

    def test_triage_cannot_forge_human_override(self):
        trace = dict(self.traces[0], trace_id="T-FORGED")
        self.assert_rejected("human_evidence_required", self.triage, "trace_append", trace)

    def test_identity_fields_cannot_override_transport(self):
        self.assert_rejected("identity_override", self.triage, "read", {"sku": "CER-102", "role": "shop_owner"})
        self.assert_rejected("identity_override", self.triage, "read", {"sku": "CER-102", "shop_id": "other-shop"})

    def test_other_shop_cannot_read_or_reuse_source_traces(self):
        self.publish()
        self.assertEqual(self.store.dispatch(self.other, "read", {"sku": "CER-102"})["notes"], [])
        self.assert_rejected("missing_source", self.other, "propose", self.payload())

    def test_sources_cannot_cross_sku(self):
        self.assert_rejected("source_scope_mismatch", self.curator, "propose", self.payload(sku="CER-999"))

    def test_trace_idempotence_and_immutability(self):
        repeated = self.store.dispatch(self.reviewer, "trace_append", self.traces[0])
        self.assertTrue(repeated["idempotent"])
        self.assertEqual(len(self.store.snapshot("demo-ceramics")["traces"]), 3)
        changed = dict(self.traces[0], summary="Changed after the fact.")
        self.assert_rejected("idempotency_conflict", self.reviewer, "trace_append", changed)

    def test_proposal_idempotence_and_collision(self):
        self.store.dispatch(self.curator, "propose", self.payload())
        again = self.store.dispatch(self.curator, "propose", self.payload())
        self.assertTrue(again["idempotent"])
        self.assert_rejected("idempotency_conflict", self.curator, "propose", self.payload(body="A different fact."))

    def test_duplicate_publication_has_one_revision_and_audit_event(self):
        self.publish()
        result = self.store.dispatch(self.lead, "publish", {
            "proposal_id": "P-V1", "expected_version": 0, "approval_reason": "Same confirmation clicked twice."})
        self.assertTrue(result["idempotent"])
        snapshot = self.store.snapshot("demo-ceramics")
        self.assertEqual(len(snapshot["revisions"]), 1)
        self.assertEqual(len([event for event in snapshot["audit"] if event["operation"] == "publish"]), 1)

    def test_stale_competing_proposal_cannot_replace_newer_note(self):
        self.store.dispatch(self.curator, "propose", self.payload("P-A"))
        self.store.dispatch(self.curator, "propose", self.payload("P-B", body="Another proposed reference."))
        self.store.dispatch(self.lead, "publish", {"proposal_id": "P-A", "expected_version": 0, "approval_reason": "Approved A."})
        self.assert_rejected("version_conflict", self.lead, "publish", {
            "proposal_id": "P-B", "expected_version": 0, "approval_reason": "Stale B."})

    def test_concurrent_separate_connections_publish_only_one_competing_note(self):
        self.store.dispatch(self.curator, "propose", self.payload("P-A"))
        self.store.dispatch(self.curator, "propose", self.payload("P-B"))
        second_store = MemoryStore(self.tmp.name)
        def act(pair):
            store, name = pair
            try:
                store.dispatch(self.lead, "publish", {"proposal_id": name, "expected_version": 0, "approval_reason": "Approved."})
                return "published"
            except MemoryOperationError as exc:
                return exc.code
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(act, [(self.store, "P-A"), (second_store, "P-B")]))
        self.assertCountEqual(outcomes, ["published", "version_conflict"])
        self.assertEqual(len(self.store.snapshot("demo-ceramics")["revisions"]), 1)

    def test_rollback_appends_revision_and_preserves_history(self):
        original = self.publish()
        self.publish(self.payload("P-V2", 1, body="Dark glaze speckles are normal decoration for this SKU."))
        request = {"note_id": "CER-102-visual-reference", "target_version": 1,
                   "expected_version": 2, "reason": "A regression made the review prompt unclear."}
        result = self.store.dispatch(self.lead, "rollback", request)
        self.assertEqual(result["note"]["version"], 3)
        self.assertEqual(result["note"]["restored_from_version"], 1)
        self.assertEqual(result["note"]["body"], original["body"])
        self.assertEqual(result["note"]["content_sha256"], original["content_sha256"])
        self.assertTrue(self.store.dispatch(self.lead, "rollback", request)["idempotent"])
        history = self.store.dispatch(self.triage, "history", {"note_id": "CER-102-visual-reference"})
        self.assertEqual([note["version"] for note in history["revisions"]], [1, 2, 3])

    def test_policy_change_needs_shop_owner(self):
        data = self.payload(note_id="CER-102-policy-amendment", kind="policy", body="Raise the cap to $50 for a future policy version.")
        self.store.dispatch(self.curator, "propose", data)
        self.assert_rejected("owner_approval_required", self.lead, "publish", {
            "proposal_id": "P-V1", "expected_version": 0, "approval_reason": "Support lead approval is insufficient."})
        note = self.store.dispatch(self.owner, "publish", {
            "proposal_id": "P-V1", "expected_version": 0, "approval_reason": "Owner approves the proposed amendment."})["note"]
        self.assertFalse(note["runtime_policy_changed"])
        self.assertEqual(note["authority"], "policy_amendment_only")

    def test_money_directive_cannot_masquerade_as_sku_fact(self):
        self.assert_rejected("policy_impact_requires_owner", self.curator, "propose", self.payload(body="Raise the cap to $50."))
        self.assert_rejected("policy_impact_requires_owner", self.curator, "propose", self.payload(body="Always refund this product."))

    def test_dynamic_financial_state_is_rejected(self):
        self.assert_rejected("volatile_or_sensitive_data", self.curator, "propose", self.payload(body="The current balance is $14."))
        self.assert_rejected("volatile_or_sensitive_data", self.reviewer, "trace_append", dict(self.traces[0], trace_id="T-SENSITIVE", summary="remaining_balance: 1400"))

    def test_missing_source_and_reused_counterexample_rejected(self):
        self.assert_rejected("missing_source", self.curator, "propose", self.payload(source_trace_ids=["T-GLAZE-1", "T-MISSING"]))
        self.assert_rejected("invalid_counterexample", self.curator, "propose", self.payload(counterexample_trace_ids=["T-GLAZE-1"]))

    def test_two_views_of_one_claim_do_not_count_as_two_precedents(self):
        trace = dict(self.traces[1], trace_id="T-SAME-CLAIM", claim_id="C-GLAZE-1")
        self.store.dispatch(self.reviewer, "trace_append", trace)
        self.assert_rejected("insufficient_independent_cases", self.curator, "propose", self.payload(source_trace_ids=["T-GLAZE-1", "T-SAME-CLAIM"]))

    def test_unreviewed_agent_success_cannot_replace_second_human_precedent(self):
        trace = dict(self.traces[1], trace_id="T-AUTO", claim_id="C-AUTO")
        self.store.dispatch(self.triage, "trace_append", trace)
        self.store.dispatch(self.curator, "propose", self.payload(source_trace_ids=["T-GLAZE-1", "T-AUTO"]))
        self.assert_rejected("human_evidence_required", self.lead, "publish", {
            "proposal_id": "P-V1", "expected_version": 0, "approval_reason": "Insufficient reviewed precedents."})

    def test_curator_includes_success_and_override_and_requires_publication(self):
        self.publish()
        result = self.store.dispatch(self.curator, "curate", {"sku": "CER-102", "proposal_id": "P-CURATE"})
        proposal = result["proposals"][0]
        self.assertEqual(proposal["source_kinds"], ["override", "success"])
        self.assertEqual(proposal["base_version"], 1)
        self.assertEqual(self.store.dispatch(self.triage, "read", {"sku": "CER-102"})["notes"][0]["version"], 1)
        self.assertEqual(result["algorithm"], "deterministic-reviewed-fact-grouping/v1")

    def test_nightly_curation_is_idempotent_before_and_after_publication(self):
        self.publish()
        first = self.store.dispatch(self.curator, "curate", {"sku": "CER-102"})["proposals"][0]
        second = self.store.dispatch(self.curator, "curate", {"sku": "CER-102"})["proposals"][0]
        self.assertEqual(first["proposal_id"], second["proposal_id"])
        self.store.dispatch(self.lead, "publish", {"proposal_id": first["proposal_id"], "expected_version": 1, "approval_reason": "Reference verified."})
        again = self.store.dispatch(self.curator, "curate", {"sku": "CER-102"})
        self.assertTrue(again["already_current"])
        self.assertEqual(again["proposals"], [])

    def test_conflicting_precedents_are_visible_and_block_publication(self):
        conflicting = dict(self.traces[1], trace_id="T-CONFLICT", claim_id="C-CONFLICT", fact_value="damage",
                           fact_statement="The same mark is an actual break.")
        self.store.dispatch(self.reviewer, "trace_append", conflicting)
        result = self.store.dispatch(self.curator, "curate", {"sku": "CER-102"})
        proposal = result["proposals"][0]
        self.assertTrue(proposal["conflicts"])
        self.assert_rejected("conflicting_evidence", self.lead, "publish", {
            "proposal_id": proposal["proposal_id"], "expected_version": 0, "approval_reason": "Conflict unresolved."})

    def test_self_approval_is_rejected(self):
        self.store.dispatch(self.lead, "propose", self.payload())
        self.assert_rejected("self_approval", self.lead, "publish", {
            "proposal_id": "P-V1", "expected_version": 0, "approval_reason": "Same author."})

    def test_historical_read_is_pinned_and_default_returns_current(self):
        self.publish()
        self.publish(self.payload("P-V2", 1, body="A reviewed product-specific note."))
        before = self.store.dispatch(self.triage, "read", {"sku": "CER-102", "note_id": "CER-102-visual-reference", "version": 1})
        after = self.store.dispatch(self.triage, "read", {"sku": "CER-102"})
        self.assertEqual(before["notes"][0]["version"], 1)
        self.assertEqual(after["notes"][0]["version"], 2)

    def test_future_effective_note_keeps_previous_effective_revision(self):
        self.publish()
        self.publish(self.payload("P-FUTURE", 1, body="Future product reference.", effective_at="2099-01-01T00:00:00Z"))
        current = self.store.dispatch(self.triage, "read", {"sku": "CER-102"})
        self.assertEqual(current["notes"][0]["version"], 1)
        self.assertEqual(self.store.snapshot("demo-ceramics")["notes"][0]["version"], 1)
        current_file = Path(self.tmp.name) / "memory/shops/demo-ceramics/skus/CER-102/CER-102-visual-reference/current.md"
        self.assertIn("version: 1\n", current_file.read_text())
        pinned = self.store.dispatch(self.triage, "read", {"sku": "CER-102", "note_id": "CER-102-visual-reference", "version": 2})
        self.assertEqual(pinned["notes"], [])

    def test_malformed_identity_versions_and_fields_are_rejected(self):
        self.assert_rejected("invalid_identifier", self.triage, "read", {"sku": "../../other-shop"})
        self.assert_rejected("invalid_version", self.curator, "propose", self.payload(base_version=True))
        self.assert_rejected("unknown_field", self.curator, "propose", self.payload(extra="No hidden instructions."))
        self.assert_rejected("invalid_date", self.curator, "propose", self.payload(effective_at="2026-12-05"))
        self.assert_rejected("invalid_json", self.curator, "propose", self.payload(base_version=float("nan")))
        self.assert_rejected("invalid_kind", self.curator, "propose", self.payload(kind=[]))

    def test_export_is_reproducible_and_cannot_override_canonical_note(self):
        self.publish()
        info = self.store.dispatch(self.triage, "export", {})
        export_root = Path(info["export_directory"])
        note_file = export_root / "skus" / "CER-102" / "CER-102-visual-reference" / "current.md"
        original = note_file.read_text()
        note_file.write_text("Tampered local export")
        self.assertNotEqual(self.store.dispatch(self.triage, "read", {"sku": "CER-102"})["notes"][0]["body"], "Tampered local export")
        self.store.dispatch(self.triage, "export", {})
        self.assertEqual(note_file.read_text(), original)
        self.assertIn("T-GLAZE-2", note_file.read_text())
        self.assertEqual(json.loads((export_root / "index.json").read_text())["notes"][0]["version"], 1)

    def test_data_survives_new_service_instance(self):
        self.publish()
        reopened = MemoryStore(self.tmp.name)
        self.assertEqual(reopened.dispatch(self.triage, "read", {"sku": "CER-102"})["notes"][0]["version"], 1)
        self.assertEqual(len(reopened.snapshot("demo-ceramics")["traces"]), 3)


if __name__ == "__main__":
    unittest.main()
