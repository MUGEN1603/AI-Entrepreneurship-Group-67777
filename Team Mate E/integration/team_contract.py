"""Apply E's canonical shared tool definitions to B's generated course contract."""
import json
from pathlib import Path


def apply_team_contracts(doc):
    spec = json.loads(Path(__file__).with_name("team_tool_contracts.json").read_text(encoding="utf-8"))
    definitions = [{"name": t["name"], "mcp_server_url": spec["memory_server_url"],
                    "mcp_server_name": spec["memory_server_name"], "display_name": t["display_name"],
                    "contract": t["contract"]} for t in spec["tools"]]
    names = {t["name"] for t in definitions}
    tools = doc["tools"]
    for i, t in enumerate(tools):
        if t["name"] == "memory_store_io":
            tools[i] = definitions[0]
            break
    else:
        raise ValueError("Missing B memory_store_io contract")
    tools.extend(t for t in definitions[1:] if t["name"] not in {x["name"] for x in tools})
    doc["bound_by_agent"]["knowledge-curator-agent"] = spec["curator_tools"]
    doc["interrupt_config"] = {f"{t['mcp_server_url']}::{t['name']}::{t['mcp_server_name']}": False for t in tools}
    doc["memory_version_meaning"] = spec["memory_version_meaning"]
    doc["_about"] += " Orders 3–4 memory endpoint is a separate placeholder pending Fleet binding; E owns the canonical memory tool contract."
    return doc
