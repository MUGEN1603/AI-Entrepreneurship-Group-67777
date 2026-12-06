"""Completed launchers for replay, evaluation, curation and the optional MCP service."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time


def main(argv=None):
    parser = argparse.ArgumentParser(prog="claimmate_e", description="ClaimMate Section E: memory and evaluation")
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="Run the complete synthetic learning-loop replay")
    demo.add_argument("--data", type=Path, default=Path("runtime/demo"))
    demo.add_argument("--output", type=Path, default=Path("evidence/latest"))
    evaluate = commands.add_parser("evaluate", help="Run synthetic policy, ledger and actual-memory comparison")
    evaluate.add_argument("--output", type=Path, default=Path("evaluation/latest"))
    score = commands.add_parser("score", help="Score one supplied JSONL prediction per fixture case")
    score.add_argument("predictions", type=Path)
    score.add_argument("--output", type=Path, default=Path("evaluation/external_score.json"))
    mcp = commands.add_parser("mcp", help="Serve authenticated Streamable HTTP MCP at /mcp")
    mcp.add_argument("--data", type=Path, default=Path(os.environ.get("CLAIMMATE_DATA", "runtime/service")))
    mcp.add_argument("--access", type=Path, default=None)
    mcp.add_argument("--host", default="127.0.0.1")
    mcp.add_argument("--port", type=int, default=8765)
    mcp.add_argument("--allowed-host", action="append", default=[])
    mcp.add_argument("--shop", default="demo-ceramics")
    mcp.add_argument("--ledger", type=Path, help="C's read-only ledger path; enables the team feed tools")
    team = commands.add_parser("team-curate", help="Run Orders 3–4 against C's completed-claims ledger")
    team.add_argument("--data", type=Path, required=True)
    team.add_argument("--ledger", type=Path, required=True)
    team.add_argument("--limit", type=int, default=100)
    team.add_argument("--preview", action="store_true")
    team.add_argument("--forever", action="store_true", help="Local scheduler fallback; do not run alongside Fleet")
    publish = commands.add_parser("team-publish", help="Human-only approval of a pending team note; prompts for private token")
    publish.add_argument("--data", type=Path, required=True)
    publish.add_argument("--access", type=Path, required=True)
    publish.add_argument("--proposal-id", required=True)
    publish.add_argument("--expected-version", type=int, required=True)
    publish.add_argument("--reason", required=True)
    nightly = commands.add_parser("nightly", help="Run proposal-only curation once or at 01:00 UTC daily")
    nightly.add_argument("--data", type=Path, default=Path("runtime/service"))
    nightly.add_argument("--shop", default="demo-ceramics")
    nightly.add_argument("--sku", default="CER-102")
    nightly.add_argument("--forever", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "demo":
        from .demo import run_demo
        result = run_demo(args.data, args.output)
        print(json.dumps(result["summary"], indent=2))
        return 0 if result["summary"]["release_gate"] == "pass" and result["demo"]["rollback"]["passed"] else 1
    if args.command == "evaluate":
        import tempfile
        from .demo import seed_memory, memory_reader
        from .evaluation import run_suite
        with tempfile.TemporaryDirectory(prefix="claimmate-evaluation-") as temp:
            store, _ = seed_memory(Path(temp))
            result = run_suite(args.output, memory_reader=memory_reader(store))
        print(json.dumps(result, indent=2))
        return 0 if result["release_gate"] == "pass" else 1
    if args.command == "score":
        from .evaluation import load_cases, load_labels, score_predictions
        from .demo import write_json
        rows = [json.loads(line) for line in args.predictions.read_text(encoding="utf-8").splitlines() if line.strip()]
        result = score_predictions(load_cases(), load_labels(), rows)
        write_json(args.output, result)
        print(json.dumps(result, indent=2))
        return 0 if not result["incidents"] else 1
    if args.command == "mcp":
        from .server import provision_access, serve
        access = args.access or args.data / "access.json"
        provision_access(access, args.shop)
        hosts = args.allowed_host or ["127.0.0.1:*", "localhost:*", "[::1]:*"]
        env_hosts = os.environ.get("CLAIMMATE_ALLOWED_HOSTS", "")
        if env_hosts:
            hosts.extend(value.strip() for value in env_hosts.split(",") if value.strip())
        print(f"ClaimMate MCP: http://{args.host}:{args.port}/mcp")
        print(f"Private caller bindings: {access.resolve()}")
        print("Use separate triage/curator credentials and human-only publisher credentials. No live payment tools.")
        serve(args.data, access, args.host, args.port, hosts, shop_id=args.shop, ledger_path=args.ledger)
        return 0
    if args.command == "team-publish":
        from getpass import getpass
        from .server import TokenBindings
        from .team import SHOP
        from .memory import MemoryStore
        principal = TokenBindings(args.access).identify("Bearer " + getpass("Human publisher credential: "))
        if principal is None or principal.shop_id != SHOP or principal.role not in {"support_lead", "shop_owner"}:
            raise PermissionError("A private team support lead or shop owner credential is required.")
        result = MemoryStore(args.data).dispatch(principal, "publish", {"proposal_id": args.proposal_id,
            "expected_version": args.expected_version, "approval_reason": args.reason})
        print(json.dumps(result, indent=2))
        return 0
    if args.command == "team-curate":
        from .team import CompletedClaims, SHOP
        from .memory import Principal
        feed = CompletedClaims(args.ledger, args.data)
        principal = Principal("local-team-curator", "curator", SHOP)
        def run_team():
            result = feed.preview(principal, args.limit) if args.preview else feed.run(principal, args.limit)
            print(json.dumps(result, indent=2), flush=True)
            return result
        if not args.forever:
            run_team()
            return 0
        if args.preview:
            parser.error("--preview and --forever are mutually exclusive")
        from .demo import write_json
        state_path = args.data / "team-schedule-state.json"
        while True:
            now = datetime.now(timezone.utc)
            today = now.date().isoformat()
            state = json.loads(state_path.read_text()) if state_path.exists() else {}
            if now.hour >= 1 and state.get("last_success_date_utc") != today:
                try:
                    while run_team()["has_more"]:
                        pass
                    write_json(state_path, {"last_success_date_utc": today, "cron_utc": "0 1 * * *"})
                except Exception as exc:
                    # No day marker on failure; persistent cursor allows retry.
                    print(f"Curation failed: {type(exc).__name__}; retry next cycle", flush=True)
            time.sleep(20)
    if args.command == "nightly":
        from .memory import MemoryStore, Principal
        from .demo import write_json
        store = MemoryStore(args.data)
        principal = Principal("scheduled-curator", "curator", args.shop)
        state_path = args.data / "schedule-state.json"

        def execute():
            result = store.dispatch(principal, "curate", {"sku": args.sku})
            write_json(args.data / "nightly-result.json", result)
            print(json.dumps(result, indent=2), flush=True)
            return result

        if not args.forever:
            execute()
            return 0
        while True:
            now = datetime.now(timezone.utc)
            last = json.loads(state_path.read_text()) if state_path.exists() else {}
            today = now.date().isoformat()
            if now.hour >= 1 and last.get("last_run_date_utc") != today:
                execute()
                write_json(state_path, {"last_run_date_utc": today, "cron_utc": "0 1 * * *"})
            time.sleep(20)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

