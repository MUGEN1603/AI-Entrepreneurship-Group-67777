"""Peer review of Member C's config.json against tools.json and the shared values.

Run from the repo root:
    python3 "Team Mate B/check_config.py" "Team Mate C/integration/config.json"
Prints PASS / CHECK lines. CHECK means: look at it, not necessarily wrong.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SHARED = {"shop": "ceramics-demo", "policy": "claims-v1", "memory": "sku-v1", "model": "d1.2",
          "cap": 4000, "cron": "0 1 * * *", "channel": "claims-review"}
SECRET = re.compile(r"(xox[abprs]-[A-Za-z0-9-]+|sk-[A-Za-z0-9]{16,}|lsv2_[A-Za-z0-9_]+|"
                    r"\"(api_?key|token|secret|password|client_secret)\"\s*:\s*\"[^\"<]{8,}\")", re.I)


def walk(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from walk(v, f"{path}.{k}" if path else k)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from walk(v, f"{path}[{i}]")
    else:
        yield path, o


def main(cfg_path):
    out = []
    ok = lambda c, msg: out.append(("PASS " if c else "CHECK") + "  " + msg)  # noqa: E731
    raw = open(cfg_path, encoding="utf-8").read()
    try:
        cfg = json.loads(raw)
        ok(True, "config.json parses as JSON")
    except json.JSONDecodeError as e:
        print("CHECK  config.json does not parse:", e)
        return
    tools = json.load(open(os.path.join(HERE, "tools.json")))
    known = {t["name"] for t in tools["tools"]} | {s["name"] for s in tools["service_operations"]}
    fleet_native = {"slack_send_channel_message", "slack_write_private_message", "slack_send_file",
                    "slack_send_file_to_user", "slack_read_channel_history"}
    leaves = list(walk(cfg))
    text = json.dumps(cfg)

    # every string listed under a key whose path mentions "tool" must be a known tool
    referenced = {v for p, v in leaves if isinstance(v, str) and "tool" in p.lower()
                  and re.fullmatch(r"[a-z][a-z0-9_]{3,}", v)}
    unknown = sorted(referenced - known - fleet_native)
    ok(not unknown, "tool names match tools.json" + ("" if not unknown else
       ": not in tools.json -> " + ", ".join(unknown)))
    ok("triage_claim" in text, "triage_claim is referenced (AGENTS.md expects it as the Triage wrapper)")
    ok("issue_refund_or_replacement" not in text or "service" in text.lower(),
       "issue_refund_or_replacement is not bound to an agent")

    for label, val in [("shop id", SHARED["shop"]), ("policy version", SHARED["policy"]),
                       ("memory version", SHARED["memory"]), ("model", SHARED["model"]),
                       ("review channel", SHARED["channel"])]:
        ok(val in text, f"{label} '{val}' present")
    ok(any(v == SHARED["cap"] for _, v in leaves) or "4000" in text, "cap 4000 cents present")
    ok("40.00" not in text or "4000" in text, "money in integer cents, not decimal dollars")

    crons = [(p, v) for p, v in leaves if isinstance(v, str) and re.fullmatch(r"(\S+\s+){4}\S+", v.strip())]
    ok(any(v.strip() == SHARED["cron"] for _, v in crons),
       f"curator schedule '{SHARED['cron']}' present" + (f" (found {[v for _, v in crons]})" if crons else ""))
    tz = [(p, v) for p, v in leaves if "timezone" in p.lower() or p.lower().endswith("tz")]
    ok(not tz or all(str(v).upper() in ("UTC", "ETC/UTC") for _, v in tz),
       "schedule time zone is UTC" + (f" (found {tz})" if tz else " (no timezone field: cron read as UTC)"))
    ok("DEMO-REVIEWER" in text and "reviewer_allowlist" in text, "slack.reviewer_allowlist contains DEMO-REVIEWER")

    hits = SECRET.findall(raw)
    ok(not hits, "no credentials or tokens" + ("" if not hits else f" -> remove: {[h[0][:12] + '...' for h in hits]}"))
    ids = [p for p, v in leaves if any(k in p.lower() for k in ("tenant_id", "organization_id", "ls_user_id",
                                                               "oauth_provider"))
           and isinstance(v, str) and v and not v.startswith("<")]
    ok(not ids, "no workspace IDs" + ("" if not ids else f" -> consider blanking: {ids}"))
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "config.json")
