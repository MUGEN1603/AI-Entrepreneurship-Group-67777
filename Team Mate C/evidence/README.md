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

## Connected demo checks to run

1. Connect the team's `triage_claim` endpoint and capture a Slack mention, the corresponding Fleet tool call and its actual response for `CM-4471`.
2. Verify `human_review` with an authorized reviewer action, recorded reason and a single simulated receipt. Check the actual route reasons from the connected backend.
3. If all live policy gates pass for `CM-4470`, capture one simulated refund. Repeat with the same shop and claim ID and verify zero additional completed actions using the backend ledger.
4. Connect the Curator to approved case data and verify the scheduled run can retrieve source trace IDs. Record whether the visual assessment used live inference or recorded scores.
