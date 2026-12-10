# ClaimMate — Section E, team integration release

**Owner:** Govind Nair, s252719 · DTU 38113 · Module 4

## Start here

- [integration/TEAM_RUNBOOK.md](integration/TEAM_RUNBOOK.md): exact C/E launch, binding, verified-review and live evidence steps.
- [claimmate_e/team.py](claimmate_e/team.py): read-only final-claim feed, persistent checkpoint and proposal-only curation.
- [SKILL.md](SKILL.md): E's group procedure for intake, escalation, human resolution, curation, publication, evaluation, replay and rollback.
- [schemas/memory_store_io.schema.json](schemas/memory_store_io.schema.json): JSON schema for `memory_store_io`.
- [evaluation/](evaluation/): 24 synthetic fixtures (`cases.json`), `reference_labels.json`, `blind_cases.csv`, `frozen_prompts.json`, and `reference_memory.json`.
- [integration/](integration/): team contracts (`team_binding.json`, `team_tool_contracts.json`, `team_contract.py`, `fleet_schedule.json`) and agent prompts (`triage.AGENTS.md`, `curator.AGENTS.md`).
- [tests/](tests/): executable unit, router, evaluation, team-integration, and MCP protocol tests.
- [reports/ClaimMate_Section_E_Individual_s252719.pdf](reports/ClaimMate_Section_E_Individual_s252719.pdf): one-page individual report.

The team service requires the accompanying B/C integration files in the repository. Use team shop `ceramics-demo`, C's existing port 8765 and private `X-ClaimMate-Key`, E's separate memory port 8766 and private role-bound bearer token.

## Running tests and CLI

From `Team Mate E`:

```bash
python3 -m unittest discover -s tests -v
uv run --python 3.13 --with-requirements requirements-mcp.txt python -m unittest discover -s tests -v
```

Use `python3 -m claimmate_e --help` for evaluation (`evaluate`), nightly curation (`nightly`), and MCP server (`mcp`) commands. On 6 December, [Gaurav’s Fleet record](../Team%20Mate%20C/evidence/fleet-slack-2026-12-06.json) recorded the live Slack and scheduled Curator runs against the shared B/C ledger.
