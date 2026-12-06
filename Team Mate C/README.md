# Team Mate C

**Gaurav Devkinandan Pandey · ClaimMate · DTU 38113 Module 4**

Fleet and Slack integration, agent exports, simulator evidence, and the individual report.

## Start here

| Folder or file | Contents |
| --- | --- |
| [agents/triage](agents/triage/) | ClaimMate Triage instructions, settings, tool list, and [original Fleet ZIP](agents/triage/ClaimMate_Triage.zip) |
| [agents/curator](agents/curator/) | ClaimMate Curator instructions, settings, tool list, and [original Fleet ZIP](agents/curator/ClaimMate_Curator.zip) |
| [integration](integration/) | Member C's [course `config.json`](integration/config.json), offline replay and [Triage MCP adapter](integration/triage_mcp.py) |
| [evidence](evidence/) | Connected Slack result, local MCP checks, archived replays and screenshots |
| [report](report/Gaurav_Pandey_ClaimMate_Individual.pdf) | One-page individual report and its editable [Markdown source](report/Gaurav_Pandey_ClaimMate_Individual.md) |
| [references](references/ClaimMate_Five_Person_Project_Plan.pdf) | The team's five-person project plan |
| [TEAM_HANDOFF.md](TEAM_HANDOFF.md) | The verified Order 1 result and owners and checks for Orders 2–4 |

## Fleet export status

The ZIPs are the original files downloaded from Fleet. Their unpacked `AGENTS.md` and `tools.json` files match the exports exactly. The unpacked `config.json` files omit the original user, organization, tenant, OAuth provider, and trigger identifiers. The ZIPs retain those identifiers. Share this full folder with the team in a private repository.

| Agent | Exported settings and test evidence |
| --- | --- |
| Triage | Seven Slack tools. The sandbox Slack mention for `CM-4471` received a threaded response. The local MCP adapter runs Member B’s router. The exported sandbox record predates that adapter. |
| Curator | Daily schedule `0 1 * * *` (`01:00 UTC`, `02:00` Copenhagen in December). The export records zero tools. A manual test preserved the source trace ID. A separate timer run reached the instruction approval step. |

The team can review the files on GitHub. Hosted agent access is managed in the Fleet workspace. Use the `integration/config.json` file as Member C's contribution when assembling the final course submission. Members B, D and E provide the course-level `tools.json`, `AGENTS.md`, and `SKILL.md`.

## Run the offline examples

From inside `Team Mate C`, run:

```bash
python3 -m json.tool integration/config.json > /dev/null
python3 integration/replay.py clear
python3 integration/replay.py chipped
```

The clear case (`CM-4470`) produces one simulated refund and the chipped case (`CM-4471`) produces one simulated replacement after an authorized test reviewer acts. Both replays return the original receipt on a repeat within the run. `--jsonl` prints the full event fields. Fresh runs create new execution IDs and start with an empty ledger. The archived traces preserve the IDs used in the Curator test.

Repository: [MUGEN1603/AI-Entrepreneurship-Group-67777](https://github.com/MUGEN1603/AI-Entrepreneurship-Group-67777).

## Run the Triage connection demo

The [MCP adapter](integration/triage_mcp.py) takes an exact synthetic claim ID, loads the seeded order and recorded visual answers, and calls Member B’s router. It keeps both claim state and tool-call results in a local SQLite database. The adapter exposes `triage_claim` for intake only. The reviewer callback and Curator case feed are separate connections.

From the repository root, verify HTTP tool discovery, both routes, authentication and receipt reuse after a restart:

```bash
uv run --python 3.13 "Team Mate C/integration/check_triage_mcp.py"
```

This check uses a temporary database. To run the demo server, leave this command running in its own Terminal window:

```bash
uv run --python 3.13 "Team Mate C/integration/triage_mcp.py"
```

The service listens at `http://127.0.0.1:8765/mcp`. Fleet needs a reachable HTTPS address. For a classroom test, start an HTTPS tunnel to port 8765 in a second window. If using Cloudflare Quick Tunnel with `cloudflared` installed, run:

```bash
cloudflared tunnel --no-autoupdate --protocol http2 --http-host-header 127.0.0.1:8765 --url http://127.0.0.1:8765
```

In Fleet, open ClaimMate Triage → Configure → Connections → Add connection → Add custom MCP. Enter the tunnel URL ending in `/mcp`, select Static Headers, and set the header name to `X-ClaimMate-Key`. Copy the local key directly to the clipboard from the repo root:

```bash
pbcopy < "Team Mate C/integration/.claimmate-runtime/fleet-key"
```

Paste it as the header **value** and save the connection. Clear the clipboard with `pbcopy < /dev/null` after saving. The key and database are ignored by Git. Keep the server and tunnel running while testing. A new Quick Tunnel generates a different URL, so update the connection when it changes.

In `#claims-review`, mention ClaimMate Triage and ask it to process synthetic claim `CM-4471` with `triage_claim`. Check the thread reply and open the Fleet trace. The first call should show order `ORD-1025`, route `human_review`, four failed gates and a null receipt. A repeat shows `return_current_state` with the original routing decision and the pending review. Use the backend trace ID to find the corresponding saved tool result.

```bash
sqlite3 "Team Mate C/integration/.claimmate-runtime/ledger.sqlite3" \
  "SELECT result FROM calls WHERE case_key = 'ceramics-demo:CM-4471' ORDER BY id;"
```


## Orders 3–4: Section E integration

The December 6 Fleet check used the connected Team E memory service and the existing B/C ledger. Triage refunded `CM-4470` once in the simulator and reused its receipt on Slack replay. A scheduled Curator run processed two completed claims without pasted input, and a manual repeat returned zero new records. See the [redacted evidence](evidence/fleet-slack-2026-12-06.json). The original Fleet ZIPs above are historical exports. Follow the [team runbook](../Team%20Mate%20E/integration/TEAM_RUNBOOK.md) for live reviewer decisions, human publication and later Triage reads.
