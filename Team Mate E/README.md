# ClaimMate — Section E, team integration release

**Owner:** Govind Nair, s252719 · DTU 38113 · Module 4

Open **ClaimMate_Section_E.html** in a browser. It works offline and needs no installation. On Windows, **Start_ClaimMate.cmd** opens it directly. The completed evidence is embedded, including the versioned memory, source traces, comparison cases and executed test results. The local role buttons are explicitly synthetic demonstrations. The blind-review screen can collect and export new reviewer labels and measured timing.

## Team integration release — start here

- `integration/TEAM_RUNBOOK.md`: exact C/E launch, binding, verified-review and live evidence steps.
- `claimmate_e/team.py`: read-only final-claim feed, persistent checkpoint and proposal-only curation.
- `evidence/team_integration/connected_replay.json`: executed connected synthetic replay using B and C code (not a live Fleet trace).
- `evidence/team_integration/reference_regression/`: fresh reference evaluation after the pinned model-version hardening. The original HTML, PDFs and `evidence/release/` are retained as the historical standalone release; their embedded results are not updated.
- `evaluation/human_review/`: separate blank A/D review forms, with `evaluation/adjudicate_human_reviews.py` to compile genuine returns.
- `reports/PITCH_HANDOFF.md`: precise metrics, scope, handoff and remaining live evidence.

The team service requires the accompanying B/C integration changes in the repository update bundle. Use team shop `ceramics-demo`, C's existing port 8765 and private X-ClaimMate-Key, E's separate memory port 8766 and private role-bound bearer token. No credential or working SQLite database is included.

## The finished deliverables

| File or directory | Purpose |
| --- | --- |
| `SKILL.md` | E's complete group procedure: intake, escalation, human resolution, curation, publication, evaluation, replay and rollback. |
| `skills/claimmate-memory-evaluation/` | Portable Fleet/Agent Skills folder containing the same skill and its supporting resources. |
| `claimmate_e/` | Implemented Python memory, reference router, simulated action ledger, evaluator, curator, launchers and authenticated MCP transport. |
| `evidence/release/` | Completed comparison, exact note diff, trace-backed v1/v2, successful rollback and case-level results. |
| `evidence/runtime_memory/` | Readable standalone synthetic memory exports (runtime SQLite excluded from delivery). |
| `evaluation/` | 24 synthetic fixtures, 12/12 split, separate oracle references, label-hidden CSV and importable LangSmith examples. |
| `integration/` | Finished MCP contracts and Section E's explicit Fleet bindings/schedule metadata. |
| `reports/` | Individual one-page PDF and complete evidence report, with editable Markdown source. |
| `tests/` | Executable acceptance tests, including actual MCP HTTP discovery and calls. |

## Running the completed programs

The browser demo works without Python. The memory and evaluation core uses Python 3.10+ and its standard library. Run **Run_Evaluation.cmd** on Windows or **run_evaluation.sh** on macOS/Linux to regenerate results. The equivalent command is `python -m claimmate_e evaluate --output evaluation/latest`.

The optional Fleet service is already implemented. **Start_Fleet_Server.cmd** / **start_fleet_server.sh** create an isolated environment, install the pinned MCP packages, provision private role-bound credentials and start the endpoint at `http://127.0.0.1:8765/mcp`. A complete Dockerfile is also supplied. A cloud Fleet agent needs the deployed service's reachable HTTPS address and its assigned credential. The first launch writes credentials privately to `runtime/service/access.json`; never give publisher credentials to the triage or curator agent. For an external hostname, supply `--allowed-host` or `CLAIMMATE_ALLOWED_HOSTS` at deployment.

`python -m claimmate_e nightly --data runtime/service` executes proposal-only curation immediately. Adding `--forever` runs the completed scheduler at 01:00 UTC daily, with catch-up after a restart. No live schedule was installed in your account.

`python -m claimmate_e score predictions.jsonl` evaluates one supplied prediction per fixture case. This gives B/C a working comparison interface without editing the evaluator. Prediction records contain `case_id`, `actual_route` and `reasons`.

## Evidence status

The completed run is a **synthetic replay**, executed against the supplied code. The fixture policy scores, observations and demo reviewers are authored. No real photos, paid model calls, live Slack/Fleet deployment, independent A/D annotations or human productivity measurements were provided. Those results are not fabricated. The test sheet and annotation interface are usable now; uncollected human measurements remain explicitly marked.

The package implements Section E and includes reference simulators for testing its interfaces. Orders 3–4 now have a direct connected synthetic replay using B/C backend code. The live team deployment still requires Fleet binding and the actual reviewer/publisher actions.

The original individual PDF and pitch slides remain historical standalone artifacts. The new pitch handoff and evidence supplement them; the assigned Week 10 reading and course submission must be confirmed by the student.

