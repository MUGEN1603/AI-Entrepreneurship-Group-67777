# Order 2 · Slack reviewer → backend: live run

Owner of the reviewer workflow: D (Akash). Backend operation: B (Arman). Fleet binding: C (Gaurav).

## What is built

`Team Mate C/integration/triage_mcp.py` now accepts `op=review_decision` on the same `triage_claim` tool:

1. Intake (`op=triage`) takes `slack_channel_id` and `slack_root_ts` and links the claim to its thread.
2. A review call gives only `claim_id`, `channel_id` and the reviewer reply's `message_ts`.
3. The server re-reads that message from Slack (`conversations.replies`). It accepts it only if it is a person's reply in the linked thread, never the parent, a bot, another channel or another thread.
4. It takes the author from Slack and checks `slack.reviewer_allowlist` in `config.json`.
5. It runs Member B's `review_decision`: a reason is required, at most one simulated receipt is issued, and repeats are ignored.

Offline check (recorded Slack thread, no token needed), from the repo root:

```bash
uv run --python 3.13 "Team Mate C/integration/check_triage_mcp.py"
```

Result saved in `Team Mate C/evidence/triage-mcp-review-local.json`:
- an unauthorized reply leaves the case unchanged;
- a reply without a reason is refused;
- the reviewer's "Replacement. Rim damage affects use." gives one receipt, `SIM-CM-4471-01`;
- the same reply again, and a later "Refund" after a server restart, are ignored;
- intake after closing returns the existing receipt.

## What the live run still needs

### 1. Reviewer Slack ID (D)

In Slack, open the reviewer's profile → ⋮ → **Copy member ID** (starts with `U`). Add it to `Team Mate C/integration/config.json`:

```json
"reviewer_allowlist": ["U0XXXXXXX"]
```

A Slack member ID is not a secret. Member B's `check_config.py` accepts real IDs as long as they differ from the fixture names.

### 2. Slack token for reading the thread (C)

The server needs a bot token that can read `#claims-review`. Fleet's own Slack connection token is not available to the server.

1. Go to api.slack.com/apps → **Create New App** → From scratch, in the demo workspace.
2. **OAuth & Permissions** → Bot Token Scopes: `channels:history` (public channel) or `groups:history` (private channel).
3. **Install to Workspace** and copy the `xoxb-…` token.
4. In Slack, `/invite` the app to `#claims-review`.
5. Store the token where Git ignores it. Either put it in the file `Team Mate C/integration/.claimmate-runtime/slack-bot-token`, or set the environment variable `SLACK_BOT_TOKEN` before starting the server. Never commit it.

### 3. Fleet instructions (C)

Replace ClaimMate Triage's instructions with:

> For the ClaimMate Triage classroom demo, work only with synthetic claims. Repeat claim IDs exactly as supplied.
>
> **New claim.** When mentioned with a claim ID, call `triage_claim` with `op=triage`, the claim ID, `slack_channel_id` set to this channel's ID and `slack_root_ts` set to the timestamp of the thread's parent message. Reply in that thread with the route and reasons exactly as returned. Report a completed remedy only when the tool returns a receipt.
>
> **Reviewer decision.** When mentioned in a claim thread after a reviewer has replied, call `triage_claim` with `op=review_decision`, the claim ID, `channel_id` and `message_ts` set to the reviewer's reply timestamp (not your own messages or the mention). Report the `result`, the decision and any `receipt_id` exactly as returned. Never state who reviewed or what they decided unless the tool returns it. If the tool refuses, say why in one sentence.
>
> If `triage_claim` is unavailable, say that case processing is unavailable. Never decline a claim yourself.

### 4. Run and save the proof (C runs the server, D reviews)

1. Restart the server and tunnel (README, "Run the Triage connection demo"). If the Fleet connection URL changed, update it.
2. In `#claims-review`, start a **new** message: `@ClaimMate Triage process synthetic claim CM-4471`. Check that the thread reply shows `human_review` and four reasons. A ledger from an earlier run already has CM-4471 but no thread link; this call adds the link.
3. **Unauthorized:** someone not on the allowlist replies `Refund. Looks fine.` then mentions Triage. Expect `review.unauthorized`, status `pending_review`, no receipt.
4. **Authorized:** the reviewer replies `Replacement. Rim damage affects use.` then mentions Triage. Expect `review.replacement`, receipt `SIM-CM-4471-01`.
5. **Repeat:** mention Triage again about the same reply. Expect `review.duplicate_ignored` and the same receipt.
6. Save:
   - screenshots of the thread and the Fleet trace;
   - the stored results:
     ```bash
     sqlite3 "Team Mate C/integration/.claimmate-runtime/ledger.sqlite3" \
       "SELECT result FROM calls WHERE case_key = 'ceramics-demo:CM-4471' ORDER BY id;"
     ```
   - a file `Team Mate C/evidence/triage-mcp-review-slack.json` in the same style as `triage-mcp-slack.json`, with `slack_mode: "live"`.

Remove the reviewer's real ID from any screenshot or file before sharing outside the team if they prefer.
