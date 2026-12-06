"""ClaimMate's scoped, approval-gated memory service.

SQLite is the canonical store. Markdown files are readable, reproducible exports;
editing an export cannot grant authority or alter the frozen refund policy. The
transport must create Principal from authenticated server-side credentials.
Only Python's standard library is needed.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import threading
from typing import Any
import uuid


ROLES = frozenset({"triage", "curator", "reviewer", "support_lead", "shop_owner", "ingestor", "evaluator"})
HUMAN_ROLES = frozenset({"reviewer", "support_lead", "shop_owner"})
TRACE_ROLES = HUMAN_ROLES | {"triage", "ingestor"}
PROPOSE_ROLES = frozenset({"curator", "support_lead", "shop_owner"})
IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,95}$")
SENSITIVE = re.compile(
    r"\b(?:remaining[_\s-]*(?:balance|refundable)|amount[_\s-]*still[_\s-]*refundable|"
    r"current[_\s-]*balance|card[_\s-]*number|api[_\s-]*key|access[_\s-]*token|password)\b",
    re.I,
)
POLICY_DIRECTIVE = re.compile(
    r"\b(?:auto[-_ ]?(?:approve|refund|deny)|automatically\s+(?:approve|refund|deny)|"
    r"(?:raise|lower|change|increase|decrease|ignore|bypass)\s+(?:the\s+)?(?:cap|threshold|policy|gate)|"
    r"(?:refund|credit)\s+(?:\d+(?:\.\d+)?\s*%|\$\d+)|"
    r"(?:always|never)\s+(?:refund|deny|approve)|(?:eligible|eligibility)\s*(?:=|:))",
    re.I,
)


class MemoryOperationError(ValueError):
    """A stable, transport-safe operation rejection."""
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message

    def as_dict(self) -> dict[str, str]:
        return {"error": self.code, "message": self.message}


@dataclass(frozen=True)
class Principal:
    actor_id: str
    role: str
    shop_id: str

    def __post_init__(self) -> None:
        _identifier(self.actor_id, "actor_id")
        _identifier(self.shop_id, "shop_id")
        if not isinstance(self.role, str) or self.role not in ROLES:
            raise MemoryOperationError("invalid_role", "Unknown authenticated role.")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _json(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (ValueError, TypeError) as exc:
        raise MemoryOperationError("invalid_json", "Only finite JSON values are supported.") from exc


def _digest(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _identifier(value: Any, name: str) -> str:
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise MemoryOperationError("invalid_identifier", f"{name} must be 1-96 letters, digits, underscores or hyphens.")
    return value


def _text(value: Any, name: str, maximum: int = 10000, allow_empty: bool = False) -> str:
    if not isinstance(value, str) or len(value) > maximum or (not value.strip() and not allow_empty):
        raise MemoryOperationError("invalid_field", f"{name} must be a nonempty string of at most {maximum} characters.")
    if "\x00" in value:
        raise MemoryOperationError("invalid_field", f"{name} contains a null character.")
    return value.strip()


def _version(value: Any, name: str = "expected_version") -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise MemoryOperationError("invalid_version", f"{name} must be a nonnegative integer.")
    return value


def _ids(value: Any, name: str, minimum: int = 0) -> list[str]:
    if not isinstance(value, list) or len(value) < minimum or len(value) > 100:
        raise MemoryOperationError("invalid_field", f"{name} must contain {minimum}-100 identifiers.")
    result = [_identifier(item, name) for item in value]
    if len(set(result)) != len(result):
        raise MemoryOperationError("invalid_field", f"{name} contains duplicate identifiers.")
    return sorted(result)


def _date(value: Any) -> str:
    if value is None:
        return _now()
    raw = _text(value, "effective_at", 40)
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise MemoryOperationError("invalid_date", "effective_at must be an ISO 8601 timestamp.") from exc
    if parsed.tzinfo is None:
        raise MemoryOperationError("invalid_date", "effective_at must include a UTC offset.")
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _fields(payload: dict[str, Any], allowed: set[str], required: set[str]) -> None:
    missing = required - set(payload)
    unknown = set(payload) - allowed
    if missing:
        raise MemoryOperationError("missing_field", "Missing required fields: " + ", ".join(sorted(missing)))
    if unknown:
        raise MemoryOperationError("unknown_field", "Unsupported fields: " + ", ".join(sorted(unknown)))


def _permit(principal: Principal, roles: set[str] | frozenset[str]) -> None:
    if principal.role not in roles:
        raise MemoryOperationError("forbidden", "The authenticated role cannot perform this operation.")


class MemoryStore:
    """Persistent memory with immutable revisions and explicit publication rights."""

    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db_path = self.root / "memory.sqlite3"
        self._lock = threading.RLock()
        with self._connection() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS traces (
                    shop_id TEXT NOT NULL, trace_id TEXT NOT NULL, sku TEXT NOT NULL,
                    claim_id TEXT NOT NULL, request_hash TEXT NOT NULL, data TEXT NOT NULL,
                    PRIMARY KEY (shop_id, trace_id));
                CREATE TABLE IF NOT EXISTS flags (
                    shop_id TEXT NOT NULL, flag_id TEXT NOT NULL, sku TEXT NOT NULL,
                    request_hash TEXT NOT NULL, data TEXT NOT NULL,
                    PRIMARY KEY (shop_id, flag_id));
                CREATE TABLE IF NOT EXISTS proposals (
                    shop_id TEXT NOT NULL, proposal_id TEXT NOT NULL, note_id TEXT NOT NULL,
                    sku TEXT NOT NULL, request_hash TEXT NOT NULL, data TEXT NOT NULL,
                    published_version INTEGER, PRIMARY KEY (shop_id, proposal_id));
                CREATE TABLE IF NOT EXISTS revisions (
                    shop_id TEXT NOT NULL, note_id TEXT NOT NULL, version INTEGER NOT NULL,
                    sku TEXT NOT NULL, data TEXT NOT NULL,
                    PRIMARY KEY (shop_id, note_id, version));
                CREATE TABLE IF NOT EXISTS heads (
                    shop_id TEXT NOT NULL, note_id TEXT NOT NULL, version INTEGER NOT NULL,
                    PRIMARY KEY (shop_id, note_id));
                CREATE TABLE IF NOT EXISTS audit (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, shop_id TEXT NOT NULL,
                    operation TEXT NOT NULL, object_id TEXT NOT NULL, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS idempotence (
                    shop_id TEXT NOT NULL, operation TEXT NOT NULL, request_key TEXT NOT NULL,
                    request_hash TEXT NOT NULL, data TEXT NOT NULL,
                    PRIMARY KEY (shop_id, operation, request_key));
            """)

    @contextmanager
    def _connection(self):
        db = sqlite3.connect(str(self.db_path), timeout=15, isolation_level="IMMEDIATE")
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=15000")
        try:
            with db:
                yield db
        finally:
            db.close()

    def dispatch(self, principal: Principal, operation: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if not isinstance(principal, Principal):
            raise MemoryOperationError("unauthenticated", "A server-authenticated Principal is required.")
        if not isinstance(payload if payload is not None else {}, dict):
            raise MemoryOperationError("invalid_payload", "The payload must be a JSON object.")
        data = dict(payload or {})
        _json(data)
        # Identity belongs to the transport. A tool call cannot nominate a role or tenant.
        for field in ("role", "actor_id", "principal", "shop_id"):
            if field in data:
                raise MemoryOperationError("identity_override", "Identity and shop scope cannot be supplied in the payload.")
        handlers = {name: getattr(self, "_" + name) for name in (
            "read", "flag", "trace_append", "propose", "publish", "rollback", "history", "curate", "export"
        )}
        if not isinstance(operation, str) or operation not in handlers:
            raise MemoryOperationError("unknown_operation", "Unsupported memory operation.")
        with self._lock:
            if operation == "export":
                _fields(data, set(), set())
                return self._export(principal, data)
            with self._connection() as db:
                # All read/validate/write phases of a mutation are one transaction.
                if operation not in {"read", "history"}:
                    db.execute("BEGIN IMMEDIATE")
                result = handlers[operation](principal, data, db)
            if operation not in {"read", "history"}:
                try:
                    self._export(principal, {})
                except OSError:
                    # The canonical transaction has committed. Do not falsely
                    # report the mutation as failed merely because an export did.
                    result["export_warning"] = "Canonical change saved; Markdown export could not be refreshed."
            return result

    def _audit(self, db: sqlite3.Connection, p: Principal, operation: str, object_id: str, details: dict[str, Any]) -> None:
        event = {"at": _now(), "actor_id": p.actor_id, "role": p.role,
                 "operation": operation, "object_id": object_id, **details}
        db.execute("INSERT INTO audit(shop_id,operation,object_id,data) VALUES(?,?,?,?)",
                   (p.shop_id, operation, object_id, _json(event)))

    def _current(self, db: sqlite3.Connection, shop: str, note: str) -> int:
        row = db.execute("SELECT version FROM heads WHERE shop_id=? AND note_id=?", (shop, note)).fetchone()
        return int(row["version"]) if row else 0

    def _revision(self, db: sqlite3.Connection, shop: str, note: str, version: int) -> dict[str, Any]:
        row = db.execute("SELECT data FROM revisions WHERE shop_id=? AND note_id=? AND version=?",
                         (shop, note, version)).fetchone()
        if row is None:
            raise MemoryOperationError("not_found", "The requested published revision does not exist in this shop.")
        return json.loads(row["data"])

    def _source_traces(self, db: sqlite3.Connection, shop: str, ids: list[str], sku: str) -> list[dict[str, Any]]:
        traces = []
        for trace_id in ids:
            row = db.execute("SELECT data FROM traces WHERE shop_id=? AND trace_id=?", (shop, trace_id)).fetchone()
            if not row:
                raise MemoryOperationError("missing_source", "A cited source trace is unavailable in this shop.")
            trace = json.loads(row["data"])
            if trace["sku"] != sku:
                raise MemoryOperationError("source_scope_mismatch", "Source traces must concern the same SKU as the note.")
            traces.append(trace)
        return traces

    def _read(self, p: Principal, d: dict[str, Any], db: sqlite3.Connection) -> dict[str, Any]:
        _fields(d, {"sku", "note_id", "version"}, {"sku"})
        sku = _identifier(d["sku"], "sku")
        if "version" in d and "note_id" not in d:
            raise MemoryOperationError("missing_field", "A pinned version requires note_id.")
        if "note_id" in d:
            note_id = _identifier(d["note_id"], "note_id")
            if "version" in d:
                version = _version(d["version"], "version")
                candidates = [self._revision(db, p.shop_id, note_id, version)] if version else []
            else:
                rows = db.execute("SELECT data FROM revisions WHERE shop_id=? AND note_id=? ORDER BY version DESC",
                                  (p.shop_id, note_id)).fetchall()
                candidates = [json.loads(row["data"]) for row in rows]
        else:
            rows = db.execute("SELECT data FROM revisions WHERE shop_id=? AND sku=? ORDER BY note_id,version DESC",
                              (p.shop_id, sku)).fetchall()
            candidates = [json.loads(row["data"]) for row in rows]
        active = {}
        for note in candidates:
            if note["sku"] == sku and note["effective_at"] <= _now() and note["note_id"] not in active:
                active[note["note_id"]] = note
        notes = list(active.values())
        return {"shop_id": p.shop_id, "sku": sku, "notes": notes,
                "scope": "published_only", "runtime_policy_changed": False,
                "order_facts_source": "shop_order_lookup; query current order and refundable balance at action time"}

    def _trace_append(self, p: Principal, d: dict[str, Any], db: sqlite3.Connection) -> dict[str, Any]:
        _permit(p, TRACE_ROLES)
        allowed = {"trace_id", "claim_id", "sku", "provenance", "kind", "summary", "image_ref", "source_ref",
                   "model_version", "policy_version", "memory_version", "occurred_at", "fact_key", "fact_value",
                   "fact_statement", "counterexample_for"}
        _fields(d, allowed, {"trace_id", "claim_id", "sku", "provenance", "kind", "summary"})
        trace = {key: _identifier(d[key], key) for key in ("trace_id", "claim_id", "sku")}
        if not isinstance(d["provenance"], str) or d["provenance"] not in {"synthetic", "live"}:
            raise MemoryOperationError("invalid_provenance", "provenance must explicitly be synthetic or live.")
        if not isinstance(d["kind"], str) or d["kind"] not in {"success", "override", "counterexample", "observation"}:
            raise MemoryOperationError("invalid_kind", "Unknown trace kind.")
        if d["kind"] in {"override", "counterexample"} and p.role not in HUMAN_ROLES:
            raise MemoryOperationError("human_evidence_required", "Overrides and counterexamples require an authenticated reviewer.")
        trace.update({"provenance": d["provenance"], "kind": d["kind"], "summary": _text(d["summary"], "summary", 3000)})
        for field in allowed - set(trace) - {"occurred_at", "memory_version"}:
            if field in d:
                trace[field] = _text(d[field], field, 3000)
        if "memory_version" in d:
            trace["memory_version"] = _version(d["memory_version"], "memory_version")
        if ("fact_key" in trace) != ("fact_value" in trace):
            raise MemoryOperationError("incomplete_fact", "fact_key and fact_value must be supplied together.")
        # Traces contain references and historical observations, never payment credentials/current balances.
        if SENSITIVE.search(_json(trace)):
            raise MemoryOperationError("volatile_or_sensitive_data", "Store a source reference instead of credentials or a current financial balance.")
        request_hash = _digest({"payload": d, "actor": p.actor_id, "role": p.role})
        old = db.execute("SELECT request_hash,data FROM traces WHERE shop_id=? AND trace_id=?",
                         (p.shop_id, trace["trace_id"])).fetchone()
        if old:
            if old["request_hash"] != request_hash:
                raise MemoryOperationError("idempotency_conflict", "An immutable trace already uses that ID with different content.")
            return {"trace": json.loads(old["data"]), "idempotent": True}
        trace.update({"shop_id": p.shop_id, "recorded_by": p.actor_id, "recorded_role": p.role,
                      "human_reviewed": p.role in HUMAN_ROLES, "recorded_at": _now(),
                      "occurred_at": _date(d.get("occurred_at"))})
        db.execute("INSERT INTO traces VALUES(?,?,?,?,?,?)", (p.shop_id, trace["trace_id"], trace["sku"],
                   trace["claim_id"], request_hash, _json(trace)))
        self._audit(db, p, "trace_append", trace["trace_id"], {"provenance": trace["provenance"]})
        return {"trace": trace, "idempotent": False}

    def _flag(self, p: Principal, d: dict[str, Any], db: sqlite3.Connection) -> dict[str, Any]:
        _permit(p, ROLES - {"evaluator"})
        _fields(d, {"flag_id", "sku", "summary", "trace_ids"}, {"flag_id", "sku", "summary", "trace_ids"})
        flag_id, sku = _identifier(d["flag_id"], "flag_id"), _identifier(d["sku"], "sku")
        trace_ids = _ids(d["trace_ids"], "trace_ids")
        self._source_traces(db, p.shop_id, trace_ids, sku)
        summary = _text(d["summary"], "summary", 3000)
        if SENSITIVE.search(summary):
            raise MemoryOperationError("volatile_or_sensitive_data", "Flags must not store credentials or current financial balances.")
        signature = _digest({"payload": d, "actor": p.actor_id})
        old = db.execute("SELECT request_hash,data FROM flags WHERE shop_id=? AND flag_id=?", (p.shop_id, flag_id)).fetchone()
        if old:
            if old["request_hash"] != signature:
                raise MemoryOperationError("idempotency_conflict", "Flag ID already has different content.")
            return {"flag": json.loads(old["data"]), "idempotent": True}
        flag = {"flag_id": flag_id, "shop_id": p.shop_id, "sku": sku, "summary": summary,
                "trace_ids": trace_ids, "created_at": _now(), "created_by": p.actor_id, "status": "recorded"}
        db.execute("INSERT INTO flags VALUES(?,?,?,?,?)", (p.shop_id, flag_id, sku, signature, _json(flag)))
        self._audit(db, p, "flag", flag_id, {"trace_ids": trace_ids})
        return {"flag": flag, "idempotent": False}

    def _propose(self, p: Principal, d: dict[str, Any], db: sqlite3.Connection) -> dict[str, Any]:
        _permit(p, PROPOSE_ROLES)
        required = {"proposal_id", "note_id", "sku", "base_version", "kind", "title", "body",
                    "source_trace_ids", "counterexample_trace_ids", "example", "counterexample", "reason"}
        _fields(d, required | {"effective_at"}, required)
        proposal = {key: _identifier(d[key], key) for key in ("proposal_id", "note_id", "sku")}
        proposal["base_version"] = _version(d["base_version"], "base_version")
        if not isinstance(d["kind"], str) or d["kind"] not in {"sku_fact", "policy"}:
            raise MemoryOperationError("invalid_kind", "A note is a sku_fact or a policy proposal.")
        proposal["kind"] = d["kind"]
        for field in ("title", "body", "example", "counterexample", "reason"):
            proposal[field] = _text(d[field], field, 12000 if field == "body" else 3000)
        combined = "\n".join(proposal[key] for key in ("title", "body", "example", "counterexample", "reason"))
        if SENSITIVE.search(combined):
            raise MemoryOperationError("volatile_or_sensitive_data", "Reusable memory must link to current data, not cache financial state or credentials.")
        if proposal["kind"] == "sku_fact" and POLICY_DIRECTIVE.search(combined):
            raise MemoryOperationError("policy_impact_requires_owner", "Policy directives belong in an explicit policy proposal for the shop owner.")
        positive_ids = _ids(d["source_trace_ids"], "source_trace_ids", 2)
        counter_ids = _ids(d["counterexample_trace_ids"], "counterexample_trace_ids", 1)
        if set(positive_ids) & set(counter_ids):
            raise MemoryOperationError("invalid_counterexample", "A counterexample must be a distinct trace.")
        positive = self._source_traces(db, p.shop_id, positive_ids, proposal["sku"])
        controls = self._source_traces(db, p.shop_id, counter_ids, proposal["sku"])
        if len({trace["claim_id"] for trace in positive}) < 2:
            raise MemoryOperationError("insufficient_independent_cases", "At least two distinct claim precedents are required.")
        if {trace["claim_id"] for trace in positive} & {trace["claim_id"] for trace in controls}:
            raise MemoryOperationError("invalid_counterexample", "The counterexample must come from a different claim.")
        values = defaultdict(set)
        for trace in positive:
            if "fact_key" in trace:
                values[trace["fact_key"]].add(trace["fact_value"])
        conflicts = [{"fact_key": key, "values": sorted(value)} for key, value in sorted(values.items()) if len(value) > 1]
        proposal.update({"source_trace_ids": positive_ids, "counterexample_trace_ids": counter_ids,
                         "conflicts": conflicts, "source_kinds": sorted({trace["kind"] for trace in positive}),
                         "provenance": sorted({trace["provenance"] for trace in positive + controls})})
        signature = _digest({"payload": d, "actor": p.actor_id})
        old = db.execute("SELECT request_hash,data,published_version FROM proposals WHERE shop_id=? AND proposal_id=?",
                         (p.shop_id, proposal["proposal_id"])).fetchone()
        if old:
            if old["request_hash"] != signature:
                raise MemoryOperationError("idempotency_conflict", "Proposal ID already has different content.")
            result = json.loads(old["data"])
            result["status"] = "published" if old["published_version"] else "pending_approval"
            result["published_version"] = old["published_version"]
            return {"proposal": result, "idempotent": True}
        current = self._current(db, p.shop_id, proposal["note_id"])
        if current != proposal["base_version"]:
            raise MemoryOperationError("version_conflict", "The note changed; prepare a new proposal against its current version.")
        if current:
            previous = self._revision(db, p.shop_id, proposal["note_id"], current)
            if previous["sku"] != proposal["sku"] or previous["kind"] != proposal["kind"]:
                raise MemoryOperationError("note_scope_immutable", "An existing note's SKU and kind cannot change.")
        proposal.update({"shop_id": p.shop_id, "status": "pending_approval", "proposed_by": p.actor_id,
                         "proposed_role": p.role, "proposed_at": _now(), "effective_at": _date(d.get("effective_at")),
                         "authority": "policy_amendment_only" if proposal["kind"] == "policy" else "evidence_only",
                         "runtime_policy_changed": False})
        db.execute("INSERT INTO proposals VALUES(?,?,?,?,?,?,NULL)", (p.shop_id, proposal["proposal_id"],
                   proposal["note_id"], proposal["sku"], signature, _json(proposal)))
        self._audit(db, p, "propose", proposal["proposal_id"], {"base_version": current, "conflicts": conflicts})
        return {"proposal": proposal, "idempotent": False}

    def _publish(self, p: Principal, d: dict[str, Any], db: sqlite3.Connection) -> dict[str, Any]:
        _permit(p, {"support_lead", "shop_owner"})
        _fields(d, {"proposal_id", "expected_version", "approval_reason"}, {"proposal_id", "expected_version", "approval_reason"})
        proposal_id = _identifier(d["proposal_id"], "proposal_id")
        expected = _version(d["expected_version"])
        reason = _text(d["approval_reason"], "approval_reason", 3000)
        row = db.execute("SELECT data,published_version FROM proposals WHERE shop_id=? AND proposal_id=?",
                         (p.shop_id, proposal_id)).fetchone()
        if row is None:
            raise MemoryOperationError("not_found", "No such proposal exists in this shop.")
        proposal = json.loads(row["data"])
        if proposal["kind"] == "policy" and p.role != "shop_owner":
            raise MemoryOperationError("owner_approval_required", "Only the shop owner can approve policy-impacting knowledge.")
        if row["published_version"]:
            revision = self._revision(db, p.shop_id, proposal["note_id"], row["published_version"])
            return {"note": revision, "idempotent": True,
                    "is_current": self._current(db, p.shop_id, proposal["note_id"]) == revision["version"]}
        if proposal["proposed_by"] == p.actor_id:
            raise MemoryOperationError("self_approval", "A proposal needs an approving person different from its author.")
        current = self._current(db, p.shop_id, proposal["note_id"])
        if expected != current or proposal["base_version"] != current:
            raise MemoryOperationError("version_conflict", "The proposal is stale; the current version must match both expected and base version.")
        if proposal["conflicts"]:
            raise MemoryOperationError("conflicting_evidence", "Conflicting source facts need a new, reconciled proposal before publication.")
        positive = self._source_traces(db, p.shop_id, proposal["source_trace_ids"], proposal["sku"])
        controls = self._source_traces(db, p.shop_id, proposal["counterexample_trace_ids"], proposal["sku"])
        if len({trace["claim_id"] for trace in positive if trace["human_reviewed"]}) < 2:
            raise MemoryOperationError("human_evidence_required", "Publication needs two distinct human-reviewed precedents.")
        if any(not trace["human_reviewed"] for trace in controls):
            raise MemoryOperationError("human_evidence_required", "The counterexample must be reviewed by a person.")
        revision = dict(proposal)
        revision.update({"status": "published", "version": current + 1, "prior_version": current,
                         "approved_by": p.actor_id, "approved_role": p.role, "approval_reason": reason,
                         "published_at": _now(), "change_type": "publication"})
        revision["content_sha256"] = _digest({key: revision[key] for key in (
            "title", "body", "sku", "kind", "example", "counterexample", "source_trace_ids", "counterexample_trace_ids")})
        self._save_revision(db, p, revision)
        db.execute("UPDATE proposals SET published_version=? WHERE shop_id=? AND proposal_id=?",
                   (revision["version"], p.shop_id, proposal_id))
        self._audit(db, p, "publish", proposal["note_id"], {"version": revision["version"], "proposal_id": proposal_id,
                    "approval_reason": reason, "runtime_policy_changed": False})
        return {"note": revision, "idempotent": False, "is_current": True}

    def _save_revision(self, db: sqlite3.Connection, p: Principal, revision: dict[str, Any]) -> None:
        db.execute("INSERT INTO revisions VALUES(?,?,?,?,?)", (p.shop_id, revision["note_id"], revision["version"],
                   revision["sku"], _json(revision)))
        db.execute("INSERT INTO heads VALUES(?,?,?) ON CONFLICT(shop_id,note_id) DO UPDATE SET version=excluded.version",
                   (p.shop_id, revision["note_id"], revision["version"]))

    def _rollback(self, p: Principal, d: dict[str, Any], db: sqlite3.Connection) -> dict[str, Any]:
        _permit(p, {"support_lead", "shop_owner"})
        _fields(d, {"note_id", "target_version", "expected_version", "reason", "rollback_id"},
                {"note_id", "target_version", "expected_version", "reason"})
        note_id = _identifier(d["note_id"], "note_id")
        target, expected = _version(d["target_version"], "target_version"), _version(d["expected_version"])
        reason = _text(d["reason"], "reason", 3000)
        request_hash = _digest({"payload": d, "actor": p.actor_id})
        rollback_id = _identifier(d["rollback_id"], "rollback_id") if "rollback_id" in d else "rollback-" + request_hash[:24]
        old = db.execute("SELECT request_hash,data FROM idempotence WHERE shop_id=? AND operation='rollback' AND request_key=?",
                         (p.shop_id, rollback_id)).fetchone()
        if old:
            if old["request_hash"] != request_hash:
                raise MemoryOperationError("idempotency_conflict", "Rollback ID already has a different request.")
            return {"note": json.loads(old["data"]), "idempotent": True}
        current = self._current(db, p.shop_id, note_id)
        if expected != current or not current:
            raise MemoryOperationError("version_conflict", "Rollback requires the current published version.")
        if target >= current or target < 1:
            raise MemoryOperationError("invalid_rollback", "Rollback must select an earlier published revision.")
        restored = self._revision(db, p.shop_id, note_id, target)
        if restored["kind"] == "policy" and p.role != "shop_owner":
            raise MemoryOperationError("owner_approval_required", "Only the shop owner can roll back policy-impacting knowledge.")
        revision = dict(restored)
        revision.update({"version": current + 1, "prior_version": current, "restored_from_version": target,
                         "change_type": "rollback", "rollback_id": rollback_id, "published_at": _now(),
                         "approved_by": p.actor_id, "approved_role": p.role, "approval_reason": reason,
                         "reason": reason, "effective_at": _now()})
        self._save_revision(db, p, revision)
        db.execute("INSERT INTO idempotence VALUES(?,?,?,?,?)", (p.shop_id, "rollback", rollback_id, request_hash, _json(revision)))
        self._audit(db, p, "rollback", note_id, {"version": revision["version"], "restored_from_version": target, "reason": reason})
        return {"note": revision, "idempotent": False}

    def _history(self, p: Principal, d: dict[str, Any], db: sqlite3.Connection) -> dict[str, Any]:
        _fields(d, {"note_id"}, {"note_id"})
        note_id = _identifier(d["note_id"], "note_id")
        rows = db.execute("SELECT data FROM revisions WHERE shop_id=? AND note_id=? ORDER BY version", (p.shop_id, note_id)).fetchall()
        return {"shop_id": p.shop_id, "note_id": note_id, "current_version": self._current(db, p.shop_id, note_id),
                "revisions": [json.loads(row["data"]) for row in rows]}

    def _curate(self, p: Principal, d: dict[str, Any], db: sqlite3.Connection) -> dict[str, Any]:
        _permit(p, PROPOSE_ROLES)
        _fields(d, {"sku", "note_id", "pattern_key", "proposal_id"}, {"sku"})
        sku = _identifier(d["sku"], "sku")
        pattern = _text(d.get("pattern_key", "glaze_speckles"), "pattern_key", 100)
        note_id = _identifier(d.get("note_id", sku + "-visual-reference"), "note_id")
        rows = db.execute("SELECT data FROM traces WHERE shop_id=? AND sku=? ORDER BY trace_id", (p.shop_id, sku)).fetchall()
        all_traces = [json.loads(row["data"]) for row in rows]
        sources = [trace for trace in all_traces if trace.get("fact_key") == pattern and trace.get("fact_statement")]
        controls = [trace for trace in all_traces if trace["kind"] == "counterexample"
                    and trace.get("counterexample_for") == pattern and trace["human_reviewed"]]
        result = {"algorithm": "deterministic-reviewed-fact-grouping/v1", "proposals": [],
                  "considers": ["success", "override", "observation", "counterexample"],
                  "runtime_policy_changed": False}
        if len({trace["claim_id"] for trace in sources if trace["human_reviewed"]}) < 2 or not controls:
            result["not_created_reasons"] = ["Need two reviewed claims with the same fact_key and a separate reviewed counterexample."]
            return result
        counts = Counter(trace["fact_value"] for trace in sources if trace["human_reviewed"])
        common_value = sorted(counts, key=lambda value: (-counts[value], value))[0]
        exemplar = next(trace for trace in sources if trace["fact_value"] == common_value and trace["human_reviewed"])
        base = self._current(db, p.shop_id, note_id)
        source_ids = sorted(trace["trace_id"] for trace in sources)
        counter_ids = sorted(trace["trace_id"] for trace in controls)
        if base:
            current_note = self._revision(db, p.shop_id, note_id, base)
            if (current_note["source_trace_ids"] == source_ids
                    and current_note["counterexample_trace_ids"] == counter_ids
                    and current_note["body"].startswith(exemplar["fact_statement"])):
                result["already_current"] = True
                result["current_version"] = base
                return result
        proposal_id = d.get("proposal_id", "curation-" + _digest([p.shop_id, sku, base, source_ids, counter_ids])[:24])
        payload = {"proposal_id": proposal_id, "note_id": note_id, "sku": sku, "base_version": base,
                   "kind": "sku_fact", "title": sku + " reviewed visual reference",
                   "body": exemplar["fact_statement"] + "\n\nUse this scoped note as visual evidence. Compare the item to the reference, inspect the rim and body for real breaks, and preserve the current human review route when uncertain.",
                   "source_trace_ids": source_ids, "counterexample_trace_ids": counter_ids,
                   "example": exemplar["summary"], "counterexample": controls[0]["summary"],
                   "reason": "Repeated reviewed observations, salient successful resolutions and a distinct damage control support a scoped reference."}
        result["proposals"].append(self._propose(p, payload, db)["proposal"])
        return result

    def snapshot(self, shop_id: str) -> dict[str, Any]:
        """Local administrative snapshot; do not expose this method as an unauthenticated tool."""
        shop = _identifier(shop_id, "shop_id")
        with self._lock, self._connection() as db:
            result: dict[str, Any] = {"shop_id": shop, "schema_version": "1.0"}
            for table, field in (("traces", "traces"), ("flags", "flags"), ("proposals", "proposals"), ("revisions", "revisions")):
                rows = db.execute("SELECT * FROM " + table + " WHERE shop_id=? ORDER BY rowid", (shop,)).fetchall()
                result[field] = []
                for row in rows:
                    item = json.loads(row["data"])
                    if table == "proposals":
                        item["published_version"] = row["published_version"]
                        item["status"] = "published" if row["published_version"] else "pending_approval"
                    result[field].append(item)
            heads = {row["note_id"]: row["version"] for row in db.execute("SELECT * FROM heads WHERE shop_id=?", (shop,))}
            result["published_heads"] = [item for item in result["revisions"] if heads.get(item["note_id"]) == item["version"]]
            active = {}
            for item in result["revisions"]:
                if item["effective_at"] <= _now() and item["version"] > active.get(item["note_id"], {}).get("version", 0):
                    active[item["note_id"]] = item
            result["notes"] = list(active.values())
            result["audit"] = [{"seq": row["seq"], **json.loads(row["data"])} for row in db.execute("SELECT * FROM audit WHERE shop_id=? ORDER BY seq", (shop,))]
            return result

    def _atomic_write(self, path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
        try:
            temporary.write_text(text, encoding="utf-8", newline="\n")
            temporary.replace(path)
        finally:
            if temporary.exists():
                temporary.unlink()

    def _markdown(self, note: dict[str, Any]) -> str:
        fields = ("note_id", "shop_id", "sku", "kind", "version", "prior_version", "authority", "proposed_by",
                  "approved_by", "approved_role", "effective_at", "published_at", "content_sha256")
        meta = "\n".join(f"{key}: {_json(note[key])}" for key in fields)
        refs = "\n".join("- " + value for value in note["source_trace_ids"])
        controls = "\n".join("- " + value for value in note["counterexample_trace_ids"])
        return (f"---\n{meta}\n---\n\n# {note['title']}\n\n{note['body']}\n\n"
                f"## Example\n\n{note['example']}\n\n## Counterexample\n\n{note['counterexample']}\n\n"
                f"## Source traces\n\n{refs}\n\n## Counterexample traces\n\n{controls}\n\n"
                f"## Approval reason\n\n{note['approval_reason']}\n\n"
                "## Authority\n\nThis exported reference does not change the router, payment balance, eligibility or reviewer permissions. "
                "Current order facts must be retrieved from shop_order_lookup at action time. "
                "SQLite revisions are canonical; local Markdown edits are not published changes.\n")

    def _export(self, p: Principal, d: dict[str, Any]) -> dict[str, Any]:
        # Serialize export with writers in other processes too; otherwise an old
        # snapshot could overwrite current.md after a newer publication.
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            return self._write_exports(p)

    def _write_exports(self, p: Principal) -> dict[str, Any]:
        snapshot = self.snapshot(p.shop_id)
        directory = self.root / "memory" / "shops" / p.shop_id
        for revision in snapshot["revisions"]:
            category = "policies" if revision["kind"] == "policy" else "skus"
            path = directory / category / revision["sku"] / revision["note_id"] / f"v{revision['version']:04d}.md"
            self._atomic_write(path, self._markdown(revision))
        for note in snapshot["notes"]:
            category = "policies" if note["kind"] == "policy" else "skus"
            self._atomic_write(directory / category / note["sku"] / note["note_id"] / "current.md", self._markdown(note))
        for key in ("traces", "audit"):
            self._atomic_write(directory / (key + ".jsonl"), "".join(_json(item) + "\n" for item in snapshot[key]))
        for key in ("flags", "proposals"):
            self._atomic_write(directory / (key + ".json"), json.dumps(snapshot[key], ensure_ascii=False, indent=2) + "\n")
        index = {"schema_version": "1.0", "shop_id": p.shop_id,
                 "notes": [{key: note[key] for key in ("note_id", "sku", "kind", "version", "content_sha256")} for note in snapshot["notes"]]}
        self._atomic_write(directory / "index.json", json.dumps(index, indent=2) + "\n")
        return {"shop_id": p.shop_id, "export_directory": str(directory), "published_notes": len(snapshot["notes"]),
                "revision_count": len(snapshot["revisions"]), "canonical_store": "SQLite", "runtime_policy_changed": False}
