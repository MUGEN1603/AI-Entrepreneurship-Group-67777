# ClaimMate team handoff

## Order 1 is verified

A Slack mention ran Fleet's `triage_claim` tool for `CM-4471`. The backend looked up `ORD-1025` and returned `human_review` with four reasons. The reply in the original thread included the matching backend trace ID. The case stayed `pending_review` with no replacement receipt. This test used recorded visual scores and simulated remedies.

- [Connected Slack and Fleet result](evidence/triage-mcp-slack.json)
- [Local MCP test](evidence/triage-mcp-local.json), including the clear claim refund, repeated requests and a server restart
- [Setup and test commands](README.md#run-the-triage-connection-demo)
- [Current config](integration/config.json), [tool contracts](../Team%20Mate%20B/tools.json) and [reviewer instructions](../Team%20Mate%20D/AGENTS.md#3-human-review)

## Order 2 is verified

Live Slack review verified for `CM-4471`. An unauthorized reply left the case pending. The authorized reviewer produced one simulated replacement, `SIM-CM-4471-01`. Replaying the same Slack reply returned the existing receipt without another change.

- [Connected Order 2 live Slack review result](evidence/triage-mcp-review-slack.json)
- [Offline Order 2 MCP review check](evidence/triage-mcp-review-local.json)

## Orders 2–4

**Order 2 status:** verified live in Slack through Fleet ([live result](evidence/triage-mcp-review-slack.json); offline check: [result](evidence/triage-mcp-review-local.json)). Steps: [Team Mate D/ORDER2_LIVE_RUN.md](../Team%20Mate%20D/ORDER2_LIVE_RUN.md).

| Order | Owners | What to connect | Proof to save |
| --- | --- | --- | --- |
| **2 · Slack reviewer → backend** | **D (Akash)** owns the reviewer workflow. **B (Arman)** owns the backend review operation. **C (Gaurav)** binds and tests it in Fleet. | Extend the MCP adapter with the review operation in the tool contract. Link the pending claim to its Slack thread. Retrieve the actual reply, verify its author and thread, and check the approved Slack reviewer ID before saving the decision. | Record one authorized replacement for `CM-4471` with its reviewer, reason, trace and simulated receipt. Replay the decision and verify the same receipt and no extra action. Show that an unauthorized reviewer leaves the case unchanged. |
| **3 · Scheduled Curator → completed claims** | **E** defines the case feed and cursor. **B** helps expose the ledger data. **C** binds and tests it in Fleet. | Give Curator a read interface for newly completed claims and traces. Return the claim ID, source trace ID, final decision and reason where applicable. Advance the cursor after a successful run. | Capture a scheduled run that fetches its own case batch, reports matching source IDs, and leaves already processed records out of the next batch. |
| **4 · Curator → approved notes → later Triage** | **E** owns the skill and evaluation. **D or the designated support lead** provides human approval. **B and C** wire the published note into the Triage path. | Connect the proposal and published-note operations in `memory_store_io`. A proposal carries source claim and trace IDs, and a human approves before publication. Later Triage reads the published version. | Show a proposal, approval, a different claim retrieving the published note and a genuine chipped-rim control that still goes to human review. Keep the v1/v2 comparison and limits for A's pitch. |

## Continuing the demo

The verified run used Gaurav's local server, SQLite ledger and a temporary HTTPS tunnel. Agree who will run the backend for the next demo. Keep the server and tunnel running while testing and update the Fleet connection if the address changes. Share credentials privately. If a teammate starts a fresh server, run `CM-4471` once to create their pending case before testing the reviewer path. The earlier run remains in the evidence file.

A assembles the group pitch and four course design files. C's group contribution is `integration/config.json`. B and D own `tools.json` and `AGENTS.md`. E owns `SKILL.md`. Each member submits their own one-page PDF via the course portal.


## Orders 3–4: Section E integration

On 6 December the connected Fleet schedule fetched `CM-4471` and `CM-4470` from the existing B/C ledger. The cursor advanced from `0` to `9`; the manual repeat returned zero completed records at cursor `9`. The clear claim produced one simulated refund and reused its receipt on Slack replay. See the [redacted Slack and Fleet record](evidence/fleet-slack-2026-12-06.json).

The three development claims are pending human review in Slack. An authorized reviewer must supply the two glaze decisions (`CM-4480`, `CM-4481`) and the chip-control decision (`CM-4482`). The support lead reviews and publishes the v1 and v2 notes. C then captures `CM-4483` at v1 and `CM-4484`/`CM-4485` at v2, including review with no receipt for the chip. See the [team runbook](../Team%20Mate%20E/integration/TEAM_RUNBOOK.md#order-4-live-proof).
