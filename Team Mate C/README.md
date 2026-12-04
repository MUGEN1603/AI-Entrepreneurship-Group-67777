# Team Mate C

**Gaurav Devkinandan Pandey · ClaimMate · DTU 38113 Module 4**

Fleet and Slack integration, agent exports, simulator evidence, and the individual report.

## Start here

| Folder or file | Contents |
| --- | --- |
| [agents/triage](agents/triage/) | ClaimMate Triage instructions, settings, tool list, and [original Fleet ZIP](agents/triage/ClaimMate_Triage.zip) |
| [agents/curator](agents/curator/) | ClaimMate Curator instructions, settings, tool list, and [original Fleet ZIP](agents/curator/ClaimMate_Curator.zip) |
| [integration](integration/) | Member C's [course `config.json`](integration/config.json) and offline replay |
| [evidence](evidence/) | Two archived JSONL replays and four screenshots, with a guide to what each one shows |
| [report](report/Gaurav_Pandey_ClaimMate_Individual.pdf) | One-page individual report and its editable [Markdown source](report/Gaurav_Pandey_ClaimMate_Individual.md) |
| [references](references/ClaimMate_Five_Person_Project_Plan.pdf) | The team's five-person project plan |
| [TEAM_HANDOFF.md](TEAM_HANDOFF.md) | The inputs and deliverables to request from each teammate |

## Fleet export status

The ZIPs are the original files downloaded from Fleet. Their unpacked `AGENTS.md` and `tools.json` files match the exports exactly. The unpacked `config.json` files omit the original user, organization, tenant, OAuth provider, and trigger identifiers. The ZIPs retain those identifiers. Share this full folder with the team in a private repository.

| Agent | Exported settings and test evidence |
| --- | --- |
| Triage | Seven Slack tools. The sandbox Slack mention for `CM-4471` received a threaded response. Claim processing through Member B's `triage_claim` endpoint is pending. |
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
