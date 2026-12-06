# Orders 3 and 4 — integration, live verification and handoff

## Implementation and authority

The existing C adapter uses B's `claims-v1` router and SQLite claim/call ledger. Section E now reads the same ledger read-only, with an identity row created by C and a separate durable cursor in `team-feed.sqlite3`. It scans call IDs in order, ignores pending, duplicate and unauthorized transitions, validates terminal reviewer authorization/receipt against the case state, and records the final decision, reason, SKU, source trace and initial trace. Checkpoint and processed IDs commit only after memory ingestion and proposal creation. Immutable trace IDs make retry safe if a crash happens after an append. A reset/replaced ledger is rejected instead of silently reusing a cursor. The feed is scoped to the classroom shop `ceramics-demo`.

The original E standalone demo uses `demo-ceramics`; it remains intact as a separate replay namespace. Do not point the team service at its prepopulated memory. In team mode C's Triage backend reads the published factual notes directly from E's shared memory store and logs actual IDs, integer versions, content hashes and source IDs. `memory_version=sku-vN` is derived from the canonical note when present; `router_memory_contract=sku-v1` is the unchanged B contract label. `memory_read.status` distinguishes no note, an unavailable read and historical records without metadata. Missing service data fails to review. A note supplies human review guidance; recorded fixture scores and B policy are never altered. No new payment tool or automatic decline is introduced.

## Start both services (C and E on the same host)

From the repo root, start the existing C server (its Slack bot token and live reviewer allowlist are configured as before). C defaults to `Team Mate C/integration/.claimmate-runtime` and creates the ledger identity on restart. If you have an existing `CLAIMMATE_RUNTIME` or `CLAIMMATE_MEMORY_DATA`, use those exact paths for both services.

```bash
uv run --python 3.13 "Team Mate C/integration/triage_mcp.py"
```

In another terminal, with an environment containing E's MCP requirements, from `Team Mate E`:

```bash
python -m pip install -r requirements-mcp.txt
python -m claimmate_e mcp --shop ceramics-demo --port 8766 --data "../Team Mate C/integration/.claimmate-runtime/section-e-memory" --ledger "../Team Mate C/integration/.claimmate-runtime/ledger.sqlite3"
```

For the team's test use a separate HTTPS tunnel to port 8766, keep the same host header as localhost (for example `cloudflared tunnel --no-autoupdate --protocol http2 --http-host-header 127.0.0.1:8766 --url http://127.0.0.1:8766`), or configure E's `--allowed-host` for the deployed hostname. The memory tool connection uses `Authorization: Bearer <curator token>` from the private `access.json` in the shared memory data directory. C's separate port 8765 and `X-ClaimMate-Key` remain unchanged. Bind the five curator tools from `team_binding.json` to the existing Fleet Curator, paste `curator.AGENTS.md` as its instructions, add the portable skill, and retain its existing 01:00 UTC schedule. Use `triage.AGENTS.md` as the updated Triage instructions; its existing triage tool is enough for the actual memory read. Never grant Fleet the publisher credential. Live exports must be downloaded from the actual workspace after binding; the course JSON is not a native export.

Local alternative when Fleet is unavailable: `python -m claimmate_e team-curate --data <memory-dir> --ledger <C-ledger>` (add `--preview` for noncommitting inspection, `--forever` for an alternative daily schedule, not both Fleet and the local scheduler). No external model call is made.

## Order 3 live proof

1. Continue on the team's existing ledger. On 6 December a temporary Fleet schedule processed CM-4470 and CM-4471 once each. A repeat returned no new completions and a preview excluded the three pending development claims. Use the original threads for CM-4480, CM-4481 and CM-4482 in #claims-review. Only stage these intakes if starting a separate demo on a fresh ledger.
2. D, or a separately authorized reviewer, inspects the synthetic case descriptions and can decide independently. If they agree with the fixture reference, use the exact structured reason marker at the beginning of each reason (followed by their own nonempty explanation):
   - CM-4480 and CM-4481: `Decline. [fact:glaze_speckles=normal] <reviewer's reason about the intact glaze>`.
   - CM-4482: `Replacement. [control:glaze_speckles] <reviewer's reason about the missing rim material>`.
   Triage reads each actual reply through its existing verified reviewer path. Do not pressure a reviewer to choose these labels if the evidence disagrees. Different decisions or absent markers deliberately yield no qualifying proposal. Only the three matching development fixtures can become learning facts; later holdout cases never do.
3. After Triage saves a verified decision, check the scheduled runs and use `claimmate_curate_completed` for any remaining completions. Keep the tool responses, source trace IDs and cursor values for every batch. If a claim was pending in an earlier batch, match its later completion to the review trace. Across runs, verify that each completed claim appears once. An unchanged repeat should return zero new records. Never reset the cursor to reproduce a result.

## Order 4 live proof

1. When the two reviewed facts and separate control have arrived, Curator proposes the generic baseline `team-CER-102-baseline-v1` (base 0). No baseline is silently seeded. A real support lead reviews the proposal and approves it using their private role-bound credential, outside Fleet. From `Team Mate E`:

```bash
python -m claimmate_e team-publish --data "../Team Mate C/integration/.claimmate-runtime/section-e-memory" --access "../Team Mate C/integration/.claimmate-runtime/section-e-memory/access.json" --proposal-id team-CER-102-baseline-v1 --expected-version 0 --reason "<actual approval reason>"
```

The command prompts for the human's private token. It is not a test approval; run it only after an authorized person approves. Reviewers may alternatively use the MCP `memory_store_io` publish operation from a separately authenticated human client.

2. Triage `CM-4483` (held-out baseline speckled cup) and capture actual v1 retrieval. Run Curator again. Even with zero new cases, it will create a v2 proposal against the now published baseline; save the returned ID, source trace IDs, and counterexample. The support lead reviews it, then runs the same command with the actual proposal ID and `--expected-version 1`. An agent credential cannot publish.
3. Triage `CM-4484`, a distinct cup with identical authored visual scores to CM-4483; confirm `memory_read.version=2` and note body. Triage fresh chipped-rim `CM-4485`; verify `human_review`, no receipt, and actual v2 retrieval. A repeat of CM-4483 still references its original v1. The memory never overrides B's gates. Save the actual Fleet/Slack trace references and redacted source events, proposal, approval, and v1/v2/control results. Do not label the local fixture replay as live.

## Evidence and independent evaluation

Run from `Team Mate E`: `python -m unittest discover -s tests -v`. For the local connected evidence set `CLAIMMATE_TEAM_EVIDENCE` to a new output JSON path before the command. The direct integration test invokes actual C and B backend functions; only MCP registration and Slack transport use test fixtures. It does not claim an HTTP MCP or cloud schedule test. `evidence/team_integration/connected_replay.json` is this replay. The revised isolated regression is under `evidence/team_integration/reference_regression`; `evidence/release` and the original PDF/HTML remain archived standalone evidence.

Send `evaluation/human_review/reviewer_A_blind.csv` and `reviewer_D_blind.csv` separately; reviewers must use the written policy and independently fill route (`auto_approve` or `review`), reason and optional measured active seconds without seeing reference labels or each other's sheet. Compile both with `python evaluation/adjudicate_human_reviews.py A.csv D.csv <output-directory>`. The script preserves both labels and disagreements, reports route agreement/kappa, and leaves adjudication blank for an actual human. Never invent labels, timings, rationale ratings, cost or live-photo accuracy.

## Remaining non-code dependencies

See `Team Mate C/evidence/fleet-slack-2026-12-06.json` in the team repository for the verified connection and temporary schedule. The operator rejected an unrelated instruction edit on both runs. Unattended nightly operation remains unverified. C keeps the same ledger reachable and captures later Triage reads. D reviews the claims and the designated support lead decides whether to publish each version. E compiles the independent evaluations, confirms the assigned Week 10 reading and submits the individual PDF personally. Share only redacted evidence. Keep credentials, runtime databases and reviewer identifiers private.
