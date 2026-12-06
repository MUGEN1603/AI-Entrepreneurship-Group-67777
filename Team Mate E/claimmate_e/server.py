"""Authenticated MCP transport. The core memory and evaluation need no packages.

HTTP identity is derived only from a server-side bearer-token binding. Agent
arguments cannot choose an actor, role or shop. Fleet can send this header using
its documented remote-MCP connection. No payment or Slack-send tool is exposed.
"""
from __future__ import annotations

import hmac
import json
import os
import secrets
import sqlite3
from pathlib import Path
from typing import Any

from .memory import MemoryStore, Principal, MemoryOperationError


def provision_access(path: Path, shop_id: str = "demo-ceramics") -> Path:
    """Create credentials once; never overwrite existing deployment bindings."""
    path = Path(path)
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    actors = [
        ("triage-service", "triage"),
        ("nightly-curator", "curator"),
        ("authorized-reviewer", "reviewer"),
        ("authorized-support-lead", "support_lead"),
        ("authorized-shop-owner", "shop_owner"),
    ]
    data = {"schema_version": 1, "bindings": [
        {"token": secrets.token_urlsafe(36), "actor_id": actor,
         "role": role, "shop_id": shop_id} for actor, role in actors
    ]}
    # O_EXCL handles two processes starting for the first time together.
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return path
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2)
        stream.write("\n")
    return path


class TokenBindings:
    def __init__(self, path: Path):
        self.path = Path(path)

    def identify(self, header: str) -> Principal | None:
        if not header.startswith("Bearer "):
            return None
        candidate = header[7:]
        if not candidate or len(candidate) > 1024:
            return None
        data = json.loads(self.path.read_text(encoding="utf-8"))
        for binding in data.get("bindings", []):
            token = binding.get("token", "")
            if token and hmac.compare_digest(token.encode(), candidate.encode()):
                return Principal(binding["actor_id"], binding["role"], binding["shop_id"])
        return None


class AuthenticatedApp:
    """Small ASGI wrapper, including lifespan delegation to the MCP SDK."""
    def __init__(self, app: Any, bindings: TokenBindings):
        self.app, self.bindings = app, bindings

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if scope.get("path") == "/health":
            body = b'{"status":"ok","service":"claimmate-section-e","payments":"none"}'
            await send({"type": "http.response.start", "status": 200,
                        "headers": [(b"content-type", b"application/json")]})
            await send({"type": "http.response.body", "body": body})
            return
        headers = dict(scope.get("headers", []))
        try:
            principal = self.bindings.identify(headers.get(b"authorization", b"").decode("utf-8"))
        except (ValueError, KeyError, OSError, TypeError):
            principal = None
        if principal is None:
            await send({"type": "http.response.start", "status": 401,
                        "headers": [(b"content-type", b"application/json"),
                                    (b"www-authenticate", b"Bearer")]})
            await send({"type": "http.response.body",
                        "body": b'{"error":"A valid server-bound bearer credential is required."}'})
            return
        scope["claimmate_principal"] = principal
        await self.app(scope, receive, send)


def create_server(data_dir: Path, access_file: Path, *, host: str = "127.0.0.1",
                  port: int = 8765, allowed_hosts: list[str] | None = None, ledger_path: Path | None = None):
    try:
        from mcp.server.fastmcp import FastMCP, Context
        from mcp.server.transport_security import TransportSecuritySettings
    except ImportError as exc:
        raise RuntimeError("The MCP service requires requirements-mcp.txt; use the provided Fleet launcher or Docker image.") from exc
    # FastMCP resolves postponed annotations from module globals.
    globals()["Context"] = Context
    store = MemoryStore(data_dir)
    mcp = FastMCP(
        "ClaimMate Memory and Evaluation",
        instructions=("Use memory_store_io for scoped memory. Curators propose; authorized humans publish. "
                      "SKU notes never change refund eligibility. Evaluation data are synthetic fixtures."),
        host=host, port=port, json_response=True, stateless_http=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=allowed_hosts or ["127.0.0.1:*", "localhost:*", "[::1]:*"],
            allowed_origins=[],
        ),
    )

    def identity(ctx: Context) -> Principal:
        request = ctx.request_context.request
        if request is None or "claimmate_principal" not in request.scope:
            raise PermissionError("No authenticated caller context.")
        return request.scope["claimmate_principal"]

    @mcp.tool()
    def memory_store_io(operation: str, payload: dict[str, Any], ctx: Context) -> dict[str, Any]:
        """Read/flag/propose/curate/publish/rollback scoped memory. Caller authority comes from the connection, never payload. Operations: read, flag, trace_append, propose, publish, rollback, history, curate, export."""
        principal = identity(ctx)
        for key in ("role", "actor_id", "principal", "authorization"):
            if key in payload:
                return {"ok": False, "error": "authority_in_payload", "message": "Caller identity is transport-bound."}
        if "shop_id" in payload and payload["shop_id"] != principal.shop_id:
            return {"ok": False, "error": "shop_scope_mismatch", "message": "This connection is bound to another shop."}
        if ledger_path is not None and operation == "trace_append":
            return {"ok": False, "error": "ledger_ingestion_required", "message": "Team traces must come from the trusted completed-claims feed."}
        try:
            return {"ok": True, "result": store.dispatch(principal, operation, payload)}
        except MemoryOperationError as exc:
            return {"ok": False, "error": exc.code, "message": str(exc)}

    @mcp.tool()
    def claimmate_run_evaluation(ctx: Context) -> dict[str, Any]:
        """Execute the packaged synthetic policy and integration suite; this is not a live visual-model benchmark."""
        principal = identity(ctx)
        if principal.role not in {"curator", "support_lead", "shop_owner"}:
            return {"ok": False, "error": "forbidden", "message": "This role cannot run evaluation jobs."}
        from .evaluation import run_suite
        from .demo import seed_memory, memory_reader
        import tempfile
        # A caller cannot supply a filesystem path or replace the frozen dataset.
        output = Path(data_dir) / "evaluations" / principal.shop_id
        # Exercise the actual memory implementation without modifying the caller's store.
        with tempfile.TemporaryDirectory(prefix="claimmate-mcp-selftest-") as temp:
            demo_store, _ = seed_memory(Path(temp))
            result = run_suite(output, memory_reader=memory_reader(demo_store))
        return {"ok": True, "result": result, "mode": "isolated_synthetic_service_selftest"}

    @mcp.tool()
    def claimmate_memory_status(ctx: Context) -> dict[str, Any]:
        """Return this shop's published memory and audit history. No payment state is stored in this memory."""
        principal = identity(ctx)
        if principal.role not in {"curator", "support_lead", "shop_owner"}:
            return {"ok": False, "error": "forbidden", "message": "Use scoped read for published SKU notes; this operation includes the curation audit."}
        return {"ok": True, "shop_id": principal.shop_id, "result": store.snapshot(principal.shop_id)}

    if ledger_path is not None:
        from .team import CompletedClaims
        feed = CompletedClaims(ledger_path, data_dir)

        @mcp.tool()
        def claimmate_completed_claims(ctx: Context, limit: int = 100) -> dict[str, Any]:
            """Preview the new finalized classroom ledger transitions without advancing the persistent cursor."""
            try:
                return {"ok": True, "result": feed.preview(identity(ctx), limit)}
            except MemoryOperationError as exc:
                return {"ok": False, "error": exc.code, "message": str(exc)}
            except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
                return {"ok": False, "error": "ledger_unavailable", "message": "Ledger read failed; no cursor was advanced."}

        @mcp.tool()
        def claimmate_curate_completed(ctx: Context, limit: int = 100) -> dict[str, Any]:
            """Fetch, ingest and propose from new finalized claims; commit the cursor only on success. Never publishes."""
            try:
                return {"ok": True, "result": feed.run(identity(ctx), limit)}
            except MemoryOperationError as exc:
                return {"ok": False, "error": exc.code, "message": str(exc)}
            except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
                return {"ok": False, "error": "ledger_unavailable", "message": "Curation failed; retry the uncommitted batch."}

    app = AuthenticatedApp(mcp.streamable_http_app(), TokenBindings(access_file))
    return mcp, app


def serve(data_dir: Path, access_file: Path, host: str, port: int, allowed_hosts: list[str], *,
          shop_id: str = "demo-ceramics", ledger_path: Path | None = None):
    import uvicorn
    provision_access(access_file, shop_id)
    if ledger_path is not None:
        if shop_id != "ceramics-demo":
            raise ValueError("The team ledger must be bound to ceramics-demo.")
        bindings = json.loads(access_file.read_text(encoding="utf-8"))["bindings"]
        if any(b["shop_id"] != shop_id for b in bindings):
            raise ValueError("Existing credentials are for a different shop. Use a fresh private access file.")
    _, app = create_server(data_dir, access_file, host=host, port=port, allowed_hosts=allowed_hosts,
                           ledger_path=ledger_path)
    uvicorn.run(app, host=host, port=port, log_level="warning")

