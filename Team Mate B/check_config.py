"""Peer review of Member C's config.json against tools.json and the shared values.

Run from the repo root:
    python3 "Team Mate B/check_config.py" "Team Mate C/integration/config.json"
Prints one result per design check. Exit status 1 means at least one needs review.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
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

    def ok(condition, message):
        out.append(("PASS   " if condition else "CHECK  ") + message)

    with open(cfg_path, encoding="utf-8") as source:
        raw = source.read()
    try:
        cfg = json.loads(raw)
    except json.JSONDecodeError as exc:
        print("CHECK  config.json does not parse:", exc)
        return 1
    if not isinstance(cfg, dict):
        print("CHECK  config.json must contain an object")
        return 1
    ok(True, "config.json parses as a JSON object")
    with open(os.path.join(HERE, "tools.json"), encoding="utf-8") as source:
        tools = json.load(source)

    agents = cfg.get("agents", {})
    triage = agents.get("triage", {})
    for field in ("shop_id", "policy_version", "memory_version", "currency"):
        ok(cfg.get(field) == tools[field], f"{field} matches tools.json ({tools[field]})")
    cap = cfg.get("auto_refund_cap_cents")
    ok(type(cap) is int and cap == tools["auto_refund_cap_cents"],
       "auto-refund cap matches tools.json in integer cents")
    ok(triage.get("model") == tools["model"], "visual model matches tools.json")
    ok(triage.get("entry_tool") == "triage_claim", "Triage calls triage_claim")
    for name, role in (("triage", "claims-triage-agent"), ("curator", "knowledge-curator-agent")):
        agent = agents.get(name, {})
        bindings = agent.get("tools", [])
        ok(agent.get("project_role") == role and isinstance(bindings, list)
           and all(isinstance(name, str) for name in bindings)
           and sorted(bindings) == sorted(tools["bound_by_agent"][role]),
           f"{name} agent bindings match the course tool contract")

    contract = next(t["contract"] for t in tools["tools"] if t["name"] == "triage_claim")
    fields = contract["input"]["triage"]
    workflow = cfg.get("workflow", {})
    ok(set(workflow.get("input_fields", [])) == set(fields), "triage input fields match the contract")
    ok(workflow.get("action_tool") == "issue_refund_or_replacement",
       "the workflow uses the guarded action service")
    examples = [e for e in contract["examples"] if e["request"]["op"] == "triage"]
    cases = cfg.get("demo_cases", {})
    for example in examples:
        req = example["request"]
        matches = [case for case in cases.values() if case.get("claim_id") == req["claim_id"]]
        valid = len(matches) == 1
        if valid:
            case = matches[0]
            payload = {key: case.get(key) for key in fields}
            payload["shop_id"] = cfg.get("shop_id")
            valid = (payload == {key: req[key] for key in fields}
                     and case.get("expected_route") == example["response"]["route"])
        ok(valid, f"{req['claim_id']} request and route match the tool example")
    ok(all(type(case.get("amount_usd_cents")) is int for case in cases.values()),
       "demo amounts use integer cents")

    schedule = cfg.get("schedule", {})
    ok(schedule.get("equivalent_utc_cron") == "0 1 * * *" and schedule.get("time_utc") == "01:00"
       and schedule.get("timezone") == "UTC", "Curator runs daily at 01:00 UTC")
    slack = cfg.get("slack", {})
    ok(slack.get("channel_name") == "#claims-review", "review channel is #claims-review")
    fixture = cfg.get("fixture_review", {}).get("reviewer_allowlist", [])
    ok(isinstance(fixture, list) and "DEMO-REVIEWER" in fixture and "DEMO-OBSERVER" not in fixture,
       "fixture permits DEMO-REVIEWER and excludes DEMO-OBSERVER")
    live = slack.get("reviewer_allowlist")
    ok(isinstance(live, list) and all(isinstance(user, str) and re.fullmatch(r"[UW][A-Z0-9]+", user)
                                      and user not in (fixture or []) for user in live),
       "live allowlist is empty or contains Slack user IDs distinct from fixture identities")

    leaves = list(walk(cfg))
    ok(not SECRET.search(raw), "no recognized credential patterns")
    ids = [p for p, v in leaves if any(k in p.lower() for k in ("tenant_id", "organization_id", "ls_user_id",
                                                               "oauth_provider"))
           and isinstance(v, str) and v and not v.startswith("<")]
    ok(not ids, "no workspace IDs" + ("" if not ids else f" -> consider blanking: {ids}"))
    print("\n".join(out))
    return int(any(line.startswith("CHECK") for line in out))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "config.json"))
