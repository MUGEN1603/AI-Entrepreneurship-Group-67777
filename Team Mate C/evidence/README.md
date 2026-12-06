# Member C evidence

## Offline replay

| Case | Route | Events | Completed simulated actions | Receipt |
| --- | --- | --- | --- | --- |
| [`CM-4470`](clear-trace.jsonl) | `auto_refund` | 7 | 1 | `SIM-CM-4470-01` |
| [`CM-4471`](chipped-trace.jsonl) | `human_review` | 11 | 1 | `SIM-CM-4471-01` |

Both runs use fixed visual answers and scripted routes. The chipped replay blocks `DEMO-OBSERVER`, records `DEMO-REVIEWER` choosing replacement because rim damage affects use, and ignores a repeated review decision. The repeat points back to the original receipt. The reviewer decision and action share trace `9b9cfafd-e48f-4aab-8500-af6fbfec298e` in the archived replay.

The [updated chipped-claim replay](chipped-trace-review-fix.jsonl) includes `refund_not_requested` and uses the fixture reviewer allowlist. The [original trace](chipped-trace.jsonl) preserves the trace ID referenced in the Curator screenshot.

The archived intake events use `ORD-4470` and `ORD-4471`. The shared demo now uses Arman’s contract examples, `ORD-1024` for the shattered cup and `ORD-1025` for the chipped cup. The claim IDs, amounts and expected outcomes are the same. The example JPG paths are placeholders. Both offline runs use recorded scores and can run without the images.

## Fleet sandbox

| Evidence | Observed result |
| --- | --- |
| [Slack Triage reply](screenshots/slack-triage.webp) | A Slack mention triggered Triage. It echoed `CM-4471` in the thread and reported the backend tool unavailable. |
| [Manual Curator run](screenshots/curator-manual.webp) | Given one manually supplied synthetic case, Curator returned the correct claim and trace IDs and found insufficient evidence for a general product note. |
| [Daily schedule](screenshots/curator-daily.webp) | The daily entry was active at `02:00` Copenhagen time. |
| [Automatic timer run](screenshots/curator-timer-approval.webp) | The temporary schedule fired. Fleet paused a proposed `AGENTS.md` wording change for approval. Completion after the pause is unverified. |

## Local Triage MCP check

The [HTTP test output](triage-mcp-local.json) records seven successful calls using two seeded claims and a temporary ledger. The chipped claim entered human review with no receipt. Four concurrent clear-claim requests yielded one simulated refund and three repeats. A server restart preserved both states. The test also rejected an unknown claim, a mismatched order, a foreign shop, a review operation, and absent or invalid authentication. These calls were made from a local MCP client.

## Connected Triage demo

A mention in `#claims-review` triggered Fleet's `triage_claim` call with `CM-4471`. Its response identified order `ORD-1025` and returned `human_review` with four reasons. The agent posted the same result and backend trace ID in the original Slack thread. The [connected test record](triage-mcp-slack.json) contains the backend result and thread references. The backend used recorded visual answers and simulated action mode. The claim stayed pending review with no receipt. Fleet also proposed an unrelated instruction edit, which was rejected before the tool call and reply completed.

## Connected Order 2 Slack review

Live Slack review verified for `CM-4471`. An unauthorized reply left the case pending. The authorized reviewer produced one simulated replacement, `SIM-CM-4471-01`. Replaying the same Slack reply returned the existing receipt without another change.

See [the Order 2 live Slack review record](triage-mcp-review-slack.json) (and the earlier [offline review check](triage-mcp-review-local.json)).

## Connected clear claim and scheduled Curator

The [December 6 evidence](fleet-slack-2026-12-06.json) records the first Slack call and replay of `CM-4470`. Both use `SIM-CM-4470-01`; the routes are `auto_refund` and `return_existing_receipt`. The scheduled Curator processed one completion per claim for `CM-4470` and `CM-4471`. The manual Fleet repeat processed zero new records. The record includes the original source trace IDs and the cursor values. The cloud transport was live, with fixture visual scores and simulated remedies.

The Order 4 development cases are staged for an authorized human reviewer. Publication and later v1/v2 reads remain pending. Follow the [team runbook](../../Team%20Mate%20E/integration/TEAM_RUNBOOK.md).
