"""Orders 3–4: bridge the real B/C classroom ledger to Section E memory.

The ledger is a trusted local system of record, opened read-only by Curator.
No role, review identity, payment instruction or cursor is supplied by the agent.
All B/C seeded claims and scores remain synthetic, even with live Slack transport.
"""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from .memory import MemoryStore, Principal, MemoryOperationError

SHOP = "ceramics-demo"
SKU = "CER-102"
NOTE = "CER-102-visual-reference"
POLICY = "claims-v1"
FACT = "Small dark speckles beneath the intact blue glaze of CER-102, when consistent with the approved product reference, are normal decoration. This does not cover missing material, a sharp or broken rim, cracks, leaks, exposed ceramic or unclear photographs."
BASELINE = "No product-specific finish guidance has been established. Inspect the rim and body and retain human review when the evidence is uncertain."
FACT_TAG = "[fact:glaze_speckles=normal]"
CONTROL_TAG = "[control:glaze_speckles]"
# The tags are meaningful ONLY on the matching development fixtures and on
# terminal, verified, human decisions. Test cases never become training facts.
DEVELOPMENT = {"CM-4480": "fact", "CM-4481": "fact", "CM-4482": "control"}
EXTRA_CASES = {
    "CM-4480": ("Dark speckles under the blue glaze; rim intact.", "speckle"),
    "CM-4481": ("Small dark dots beneath the glaze on another cup.", "speckle"),
    "CM-4482": ("A piece of ceramic is missing from the rim.", "chip"),
    "CM-4483": ("Dark speckles on intact blue cup; no visible break.", "speckle"),
    "CM-4484": ("Dark speckles on intact blue cup; no visible break.", "speckle"),
    "CM-4485": ("Fresh chipped rim; a piece of the rim is missing.", "chip"),
    "CM-4486": ("Dark spots, please check the glaze and rim.", "speckle"),
}


def extend_fixtures(cases, answers, shop, d1, chipped_answers):
    """Use B's typed fixture format and current shop/order facts. No live images."""
    base = shop[("ORD-1024", "L1")]
    for i, (claim_id, (description, kind)) in enumerate(EXTRA_CASES.items(), 1030):
        order_id = f"ORD-{i}"
        cases[claim_id] = {"claim_id": claim_id, "order_id": order_id, "line_id": "L1",
                           "sku": SKU, "claim_text": description, "photo_ref": f"synthetic://{claim_id}",
                           "requested_remedy": "unspecified", "amount_usd_cents": 2800,
                           "expected_route": "human_review"}
        shop[(order_id, "L1")] = {**base, "order_total_cents": 2800, "line_paid_cents": 2800,
                                    "remaining_refundable_cents": 2800}
        answers[claim_id] = chipped_answers() if kind == "chip" else d1(
            has_damage=.40, matches_sku=.96, review=.04,
            sev={"shattered": .02, "chipped": .08, "box_only": .03, "intact": .82, "unclear": .05})


def ensure_ledger_identity(db):
    """Run within C's ledger initialization; ID survives restarts, not reset."""
    db.execute("CREATE TABLE IF NOT EXISTS section_e_ledger_identity (singleton INTEGER PRIMARY KEY CHECK(singleton=1), ledger_id TEXT NOT NULL)")
    db.execute("INSERT OR IGNORE INTO section_e_ledger_identity VALUES(1,?)", (str(uuid4()),))


def published_context(data_dir, shop_id, sku):
    """Called by C on new intake, prior to B's deterministic route decision."""
    if shop_id != SHOP:
        raise ValueError("Unsupported team shop")
    try:
        notes = MemoryStore(data_dir).dispatch(Principal("team-triage-service", "triage", SHOP),
                                              "read", {"sku": sku})["notes"]
        # Only factual notes can be supplied as visual context; never policy proposals.
        notes = [{k: n[k] for k in ("note_id", "version", "body", "content_sha256", "source_trace_ids",
                                    "counterexample_trace_ids", "provenance")}
                 for n in notes if n["kind"] == "sku_fact"]
        current = next((n for n in notes if n["note_id"] == f"{sku}-visual-reference"), None)
        return {"status": "published" if notes else "no_published_notes", "notes": notes,
                "note_id": current["note_id"] if current else None,
                "version": current["version"] if current else None,
                "authority": "evidence_only"}
    except (OSError, sqlite3.Error, MemoryOperationError, KeyError, TypeError, ValueError):
        return {"status": "unavailable", "notes": [], "note_id": None, "version": None,
                "authority": "evidence_only"}


def trace_memory(context, contract_version="sku-v1"):
    """Separate the router contract label from actually retrieved revision IDs."""
    version = context.get("version")
    return {"memory_version": f"sku-v{version}" if version is not None else contract_version,
            "memory_version_source": "published_note" if version is not None else "router_contract_only",
            "router_memory_contract": contract_version, "memory_read": context}


def historical_context(first):
    return first.get("memory_read", {"status": "historical_not_recorded", "notes": [],
                                     "note_id": None, "version": None, "authority": "evidence_only"})


class CompletedClaims:
    """Durable at-least-once ingestion with an idempotent memory sink.

    Cursor counts *call rows*, not claim creation time. A claim pending at a
    previous scan is delivered when its later terminal transition is recorded.
    A separate local checkpoint serializes scheduled consumers. The cursor is
    committed only after all appends and proposal creation succeed; retries
    reuse immutable source IDs. A replaced ledger is rejected, not skipped.
    """
    def __init__(self, ledger_path, data_dir):
        self.ledger_path = Path(ledger_path).resolve()
        self.data_dir = Path(data_dir).resolve()
        self.store = MemoryStore(self.data_dir)
        self.checkpoint = self.data_dir / "team-feed.sqlite3"
        with closing(sqlite3.connect(self.checkpoint, timeout=30)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS cursor (shop_id TEXT PRIMARY KEY, ledger_id TEXT NOT NULL, last_id INTEGER NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS processed (shop_id TEXT NOT NULL, claim_id TEXT NOT NULL, trace_id TEXT NOT NULL, PRIMARY KEY(shop_id,claim_id))")

    @staticmethod
    def _permit(p):
        if p.shop_id != SHOP or p.role != "curator":
            raise MemoryOperationError("forbidden", "Only the team shop's authenticated curator may consume the completed feed.")

    def _open_ledger(self):
        return sqlite3.connect(self.ledger_path.as_uri() + "?mode=ro", uri=True, timeout=15)

    @staticmethod
    def _checkpoint(db, ledger_id):
        row = db.execute("SELECT ledger_id,last_id FROM cursor WHERE shop_id=?", (SHOP,)).fetchone()
        if row and row[0] != ledger_id:
            raise MemoryOperationError("ledger_replaced", "Checkpoint belongs to another ledger; use a fresh explicitly selected memory directory or reconcile the old ledger.")
        return row[1] if row else 0

    @staticmethod
    def _terminal(call_id, key, output, state, first, ledger_id):
        if output.get("shop_id") != SHOP:
            return None
        claim_id = output.get("claim_id")
        if not isinstance(claim_id, str) or key != f"{SHOP}:{claim_id}":
            raise MemoryOperationError("ledger_mismatch", "Case key does not match the stored transition.")
        if output.get("op") == "review_decision":
            if not output.get("changed") or output.get("status") not in {"completed", "declined"}:
                return None
            final = output.get("decision")
            if final not in {"refund", "replacement", "decline"} or output.get("result") != f"review.{ 'declined' if final == 'decline' else final }":
                raise MemoryOperationError("ledger_mismatch", "Unrecognized final review transition.")
            actor, reason = output.get("reviewer_slack_id"), output.get("reason")
            timestamp = output.get("slack", {}).get("message_ts")
            if (not actor or not timestamp or not isinstance(reason, str) or not reason.strip()
                    or state.get("authorization") != f"human:{actor}:{timestamp}"
                    or state.get("status") != output["status"] or state.get("reason") != reason
                    or (final != "decline" and (state.get("remedy") != final or not state.get("receipt_id") or state.get("receipt_id") != output.get("receipt_id")))):
                raise MemoryOperationError("ledger_mismatch", "Final reviewer identity/decision/reason does not match ledger authorization.")
            if output.get("slack_mode") not in {"fixture", "live"}:
                raise MemoryOperationError("ledger_mismatch", "Reviewer transport mode is not recorded.")
            review_mode = output["slack_mode"]
        elif output.get("route") == "auto_refund" and output.get("status") == "completed":
            if (state.get("authorization") != f"router:{POLICY}:{output.get('trace_id')}"
                    or state.get("status") != "completed" or state.get("remedy") != "refund"
                    or not state.get("receipt_id") or state.get("receipt_id") != output.get("receipt_id")):
                raise MemoryOperationError("ledger_mismatch", "Automatic terminal transition does not match the guarded receipt.")
            final, actor, reason, review_mode = "refund", None, None, None
        else:
            return None
        # Legacy C fixtures all use this exact SKU; new output records sku explicitly.
        sku = output.get("sku") or first.get("sku") or (SKU if claim_id in {"CM-4470", "CM-4471"} else None)
        if not sku or not output.get("trace_id") or not first.get("trace_id") or output.get("action_mode") != "simulated":
            raise MemoryOperationError("ledger_mismatch", "Final transition is missing its trusted SKU, source trace or simulation mode.")
        return {"shop_id": SHOP, "sku": sku, "claim_id": claim_id,
                "source_trace_id": output["trace_id"], "initial_trace_id": first["trace_id"],
                "final_decision": final, "reviewer_reason": reason, "reviewer_id": actor,
                "review_mode": review_mode, "provenance": "synthetic", "call_id": call_id,
                "source_ref": f"team-ledger://{ledger_id}/{call_id}",
                "receipt_id": state.get("receipt_id"), "status": state["status"]}

    def _scan(self, db, limit):
        if type(limit) is not int or not 1 <= limit <= 500:
            raise MemoryOperationError("invalid_limit", "limit must be an integer from 1 to 500.")
        with closing(self._open_ledger()) as ledger, ledger:
            ledger.execute("BEGIN")  # consistent snapshot of identity, states and calls
            row = ledger.execute("SELECT ledger_id FROM section_e_ledger_identity WHERE singleton=1").fetchone()
            if not row:
                raise MemoryOperationError("ledger_uninitialized", "Restart C's updated adapter to initialize the ledger identity.")
            ledger_id = row[0]
            cursor = self._checkpoint(db, ledger_id)
            head = ledger.execute("SELECT coalesce(max(id),0) FROM calls").fetchone()[0]
            if head < cursor:
                raise MemoryOperationError("ledger_rewound", "Source ledger has been truncated; manual reconciliation required.")
            rows = ledger.execute("SELECT calls.id,calls.case_key,calls.result,claims.state,claims.first_result FROM calls JOIN claims USING(case_key) WHERE calls.id>? ORDER BY calls.id LIMIT ?", (cursor,limit)).fetchall()
            # Never silently skip an orphaned call.
            if len(rows) != ledger.execute("SELECT count(*) FROM (SELECT id FROM calls WHERE id>? ORDER BY id LIMIT ?)",(cursor,limit)).fetchone()[0]:
                raise MemoryOperationError("ledger_mismatch", "An orphaned call lacks its case record.")
            records = []
            seen = {}
            for call_id,key,raw,raw_state,raw_first in rows:
                record = self._terminal(call_id,key,json.loads(raw),json.loads(raw_state),json.loads(raw_first),ledger_id)
                if record is None:
                    continue
                old = db.execute("SELECT trace_id FROM processed WHERE shop_id=? AND claim_id=?", (SHOP,record["claim_id"])).fetchone()
                previous = old[0] if old else seen.get(record["claim_id"])
                if previous is not None:
                    if previous != record["source_trace_id"]:
                        raise MemoryOperationError("ledger_mismatch", "Multiple final transitions for a single claim.")
                    continue
                seen[record["claim_id"]] = record["source_trace_id"]
                records.append(record)
            watermark = rows[-1][0] if rows else cursor
            return {"shop_id": SHOP, "ledger_id": ledger_id, "cursor_before": cursor,
                    "scanned_through": watermark, "scanned_calls": len(rows), "has_more": watermark < head,
                    "records": records, "provenance": "synthetic_classroom_ledger"}

    def preview(self, p, limit=100):
        self._permit(p)
        with closing(sqlite3.connect(self.checkpoint, timeout=30)) as db, db:
            return {**self._scan(db, limit), "cursor_committed": False}

    def _ingest(self, r):
        # Trust only the actual terminal authorization read from C's local ledger.
        # Do not put arbitrary customer/reviewer text or balances into reusable memory.
        actor = r["reviewer_id"]
        role = "reviewer" if actor else "ingestor"
        actor_id = "ledger-review-" + hashlib.sha256(actor.encode()).hexdigest()[:20] if actor else "team-ledger-ingestor"
        trace = {"trace_id": r["source_trace_id"], "claim_id": r["claim_id"], "sku": r["sku"],
                 "provenance": "synthetic", "kind": "override" if actor else "success",
                 "summary": f"Classroom ledger final decision: {r['final_decision']}. See the source transition for the recorded reason.",
                 "source_ref": r["source_ref"], "policy_version": POLICY, "model_version": "d1.2-fixture"}
        reason = r["reviewer_reason"] or ""
        fixture = DEVELOPMENT.get(r["claim_id"])
        if actor and r["sku"] == SKU and fixture == "fact" and r["final_decision"] == "decline" and reason.startswith(FACT_TAG) and len(reason.strip()) > len(FACT_TAG):
            trace.update(fact_key="glaze_speckles", fact_value="normal", fact_statement=FACT,
                         summary="Authorized classroom reviewer recorded that the intact glaze matches the synthetic speckled finish reference; no chip was established.")
        elif actor and r["sku"] == SKU and fixture == "control" and r["final_decision"] == "replacement" and reason.startswith(CONTROL_TAG) and len(reason.strip()) > len(CONTROL_TAG):
            trace.update(kind="counterexample", counterexample_for="glaze_speckles",
                         summary="Authorized classroom reviewer recorded missing material at the rim and selected simulated replacement; the finish note does not cover this damage.")
        return self.store.dispatch(Principal(actor_id, role, SHOP), "trace_append", trace)

    def _propose(self, p):
        snap = self.store.snapshot(SHOP)
        traces = snap["traces"]
        positive = [t for t in traces if t["sku"] == SKU and t.get("fact_key") == "glaze_speckles" and t.get("fact_value") == "normal" and t["human_reviewed"] and DEVELOPMENT.get(t["claim_id"]) == "fact"]
        controls = [t for t in traces if t["sku"] == SKU and t.get("counterexample_for") == "glaze_speckles" and t["human_reviewed"] and DEVELOPMENT.get(t["claim_id"]) == "control"]
        if len({t["claim_id"] for t in positive}) < 2 or not controls:
            return {"proposals": [], "reason": "Need two distinct tagged, finalized development reviews and a distinct tagged rim control."}
        head = next((n for n in snap["published_heads"] if n["note_id"] == NOTE), None)
        if head is None:
            # Establish the generic v1 through the normal human publication gate;
            # never copy the standalone demo's synthetic approval into team state.
            payload = {"proposal_id": "team-CER-102-baseline-v1", "note_id": NOTE, "sku": SKU, "base_version": 0,
                       "kind": "sku_fact", "title": "CER-102 generic inspection reference", "body": BASELINE,
                       "source_trace_ids": sorted(t["trace_id"] for t in positive),
                       "counterexample_trace_ids": sorted(t["trace_id"] for t in controls),
                       "example": "Development cases need a product reference to interpret the surface marks.",
                       "counterexample": "Missing material at the rim is physical damage requiring human review.",
                       "reason": "Establish the generic baseline before the factual comparison."}
            result = self.store.dispatch(p, "propose", payload)
            return {"proposals": [result["proposal"]], "stage": "baseline_pending_human_approval"}
        if head["change_type"] == "rollback":
            return {"proposals": [], "reason": "An authorized rollback is in effect; curator must not automatically undo it."}
        if head["version"] > 1:
            return {"proposals": [], "reason": "Team comparison note is already published; further changes require separate evidence and review."}
        return {**self.store.dispatch(p, "curate", {"sku": SKU, "note_id": NOTE}), "stage": "v2_pending_human_approval"}

    def run(self, p, limit=100, *, after_ingest=None):
        self._permit(p)
        with closing(sqlite3.connect(self.checkpoint, timeout=30)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            batch = self._scan(db, limit)
            for r in batch["records"]:
                self._ingest(r)
                db.execute("INSERT INTO processed VALUES(?,?,?)", (SHOP,r["claim_id"],r["source_trace_id"]))
            if after_ingest:  # trusted test-only fault injection, not exposed to MCP
                after_ingest()
            # Stable actor ensures a retry with another authorized Curator token
            # cannot conflict with the already persisted proposal idempotency key.
            proposal = self._propose(Principal("team-scheduled-curator", "curator", SHOP))
            db.execute("INSERT INTO cursor VALUES(?,?,?) ON CONFLICT(shop_id) DO UPDATE SET last_id=excluded.last_id", (SHOP,batch["ledger_id"],batch["scanned_through"]))
            return {**batch, "curation": proposal, "cursor_after": batch["scanned_through"],
                    "cursor_committed": True, "runtime_policy_changed": False,
                    "publication_performed": False, "trigger": "invoked_tool_or_local_test"}
