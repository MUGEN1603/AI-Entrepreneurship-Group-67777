# AGENTS.md: ClaimMate

ClaimMate handles damaged-item claims for one fragile-goods webshop (`ceramics-demo`). A customer reports a broken ceramic cup with a photo. Agents do the fast, repeatable work: reading the claim, checking the photo with narrow typed questions, and remembering what the shop has learned. People keep every decision that is uncertain, adverse or changes policy. That split is how ClaimMate combines token capital with human capital.

This file defines the agents, who may do what, and how a claim moves between agents and people.

## 0. Shared values

These must be identical in `config.json`, `tools.json`, `SKILL.md` and the pitch.

| Item | Value |
| --- | --- |
| Shop, currency | `ceramics-demo`, USD, money in integer cents |
| Auto-refund cap | $40.00 (`4000` cents). $40.01 goes to review. |
| Versions | policy `claims-v1`, memory `sku-v1`, visual model `d1.2` |
| Case key | `shop_id` + `claim_id`. This is also the idempotency key for actions. |
| Review channel | `#claims-review`, one thread per claim |
| Curator schedule | `0 1 * * *` UTC (02:00 Copenhagen in December) |
| Action mode | `simulated`. No real money moves in the demo. |
| Demo cases | `CM-4470`: $24 shattered cup, expected `auto_refund`. `CM-4471`: $28 chipped cup, expected `human_review`. Both are SKU `CER-102`. |

## 1. Who may do what

| Actor | Issue an action | Decline a claim | Propose a rule or note | Publish a rule or note |
| --- | --- | --- | --- | --- |
| Triage agent | No | No | Flag a gap only | No |
| Router and action service (code) | Yes, one simulated refund, only when every gate passes | **Never** | No | No |
| Reviewer (authorized human) | Yes: refund or replacement | **Yes, with a written reason** | No | No |
| Support lead | Yes, when resolving an exception | Yes, with a reason | Yes | SKU notes only |
| Shop owner / policy owner | Yes | Yes | Yes | Yes, including eligibility and the cap |
| Curator agent | No | No | Yes, marked pending approval | No |

Hard rules for every agent:
1. **No automatic denial.** A missing, low, invalid or timed-out result sends the claim to a reviewer. It never produces a denial.
2. **Code decides, the model judges.** The visual model answers typed questions. The router applies the policy. No agent writes a free-text verdict.
3. **No receipt, no remedy.** A remedy is reported as done only when the action service returns a receipt.
4. **One action per claim.** A repeat of the same `shop_id` + `claim_id` returns the existing receipt or the current state. It never issues a second action.
5. **Memory holds precedents, not money.** Notes store references, reasons and trace IDs. Order facts and balances are re-read at action time.

## 2. claims-triage-agent

| Field | Value |
| --- | --- |
| Fleet name | ClaimMate Triage |
| Trigger | @mention in `#claims-review` with a synthetic claim ID. A webshop `claim.created` webhook is the planned production intake. It is specified, not built. |
| Triage request | `op=triage`, `shop_id`, `claim_id`, `order_id`, `line_id`, `photo_ref`, `claim_text`, `requested_remedy`, plus `slack_channel_id` and `slack_root_ts` of the claim thread so a reviewer can resolve it there. The classroom intake looks up the synthetic claim from its ID. |
| Design tools | `triage_claim` (guarded service that runs `shop_order_lookup`, then `liquid_d1_system1`, then the policy router), `slack_post_review_card`, `memory_store_io` (read and flag only) |
| Bound in Fleet now | Fleet Slack tools and `triage_claim` through the temporary classroom MCP connection. Intake is verified live. The adapter also handles `op=review_decision`. That path is verified live in Slack through Fleet for `CM-4471` (see Section 3). |
| Memory scope | Reads approved SKU notes and current policy. May flag a missing or contradictory note. May not write notes. |

**Outcome prompt**

> Resolve eligible, clearly shattered, low-value claims promptly under the current shop policy. Send uncertain, high-value and potentially adverse cases to a reviewer with the evidence and the reason. Persist the outcome and flag missing shop knowledge.

**Operating rules**
1. Work only with synthetic claims. Repeat claim IDs exactly as supplied.
2. Call `triage_claim` and report the route and reasons it returns, word for word.
3. If `triage_claim` is unavailable or times out, say that case processing is unavailable. Do not guess a route.
4. Reply in the thread of the message that started the run. Pass that thread's channel ID and parent timestamp to `triage_claim`.
5. If a needed SKU note or policy rule is missing, raise a knowledge flag through `memory_store_io` with the claim and trace IDs.
6. When mentioned in a claim thread after a reviewer has replied, call `triage_claim` with `op=review_decision`, the claim ID, the channel ID and the reviewer reply's timestamp. Report the result and any receipt. Never state who the reviewer is or what they decided; the service reads both from Slack.

**Visual questions** (System One: each has a state, type, instructions and criteria; the router reads the answers)

| ID | Type | Question |
| --- | --- | --- |
| `has_photo` | noul | Is the ordered product visible in a usable photo? |
| `has_damage` | noul | Is the item itself broken, cracked or chipped? Carton damage alone does not count. |
| `matches_sku` | noul | Does the item match the ordered SKU's description, shape and colour? |
| `severity` | choice | One of `shattered`, `chipped`, `box_only`, `intact`, `unclear` |
| `damage_box` | box | Where is the damage? The reviewer sees the crop. |
| `review_signal` | noul | Are there screenshot borders, stock watermarks or similar cues? Used only to request review, never as a fraud verdict. |

**Auto-refund gates, policy `claims-v1`.** The router is the authority. They are listed here so reviewers can read the card.

| Gate | Passes when |
| --- | --- |
| Order | Eligible, delivered, paid, single-line, USD, no prior remedy or open duplicate |
| Value | Order total ≤ $40.00 and refund ≤ remaining balance |
| Request | The customer asked for a refund |
| Photo | `has_photo` ≥ 0.95 |
| Damage | `has_damage` ≥ 0.90 |
| SKU match | `matches_sku` ≥ 0.90 |
| Severity | Top label `shattered` with probability ≥ 0.85 |
| Review signal | `review_signal` ≤ 0.15 |
| Box | Damage box found, valid and in bounds |

All gates pass: the router sends one simulated refund to the action service. Any gate fails: the claim goes to human review with every failed reason kept.

## 3. Human review

Owner: Member D. This is the path for `CM-4471`.

**When a claim goes to review:** any gate fails, a replacement is requested, a prior remedy is uncertain, or a tool returns an error.

**The review card** (posted in the claim's thread) shows:
- Claim ID, order ID, SKU, amount, and the customer's words
- Photo link and damage-box crop
- Scores and **which gates failed**, by reason code
- Policy and memory version, and any approved SKU note for that SKU
- Allowed actions: **refund**, **replacement**, **request evidence**, **decline**

**Example: `CM-4471`** (Member C's offline replay, `python3 "Team Mate C/integration/replay.py" chipped` from the repository root, fixture scores)

| Field | Value |
| --- | --- |
| Claim | $28 blue cup, SKU `CER-102`. "The cup has a small chip on the rim." |
| Scores | damage 0.88, SKU match 0.95, severity `chipped` 0.68, review signal 0.02 |
| Failed gates | `refund_not_requested`, `damage_below_min`, `severity_not_shattered`, `severity_probability_below_min`. The customer reported damage and did not request a refund. |
| Reviewer | `DEMO-REVIEWER` chooses replacement. Reason: "Rim damage affects use." |
| Receipt | `SIM-CM-4471-01`. A second click and a repeat both return this receipt. |
| Rejected | `DEMO-OBSERVER` is not authorized. The click is logged and ignored. |

**Reviewer rules**
1. **Identity.** For a connected review, check the Slack author against `slack.reviewer_allowlist`. The live reviewer is Akash (Member D, Slack ID `U0CPUCMSV8S`). Everyone else, including the agent, is refused. The offline replay uses `fixture_review.reviewer_allowlist` and rejects `DEMO-OBSERVER`. Two separate gates apply to a live reviewer: the backend allowlist above, and Fleet's own access setting for the ClaimMate Triage bot. A person missing from the Fleet setting gets "This bot is private and can only be used by people authorized to interact with it" and nothing reaches the backend. Because the backend verifies the author of the linked reply, not the person who mentions Triage, an operator with Fleet access may send the record request for the reviewer's own reply. The decision and reason must still be the reviewer's.
2. **Review reply.** The reviewer posts “Replacement. Rim damage affects use.” in the claim thread, then mentions Triage in a follow-up in that thread to resume the case. Triage calls `triage_claim` with `op=review_decision`, the claim ID, the channel ID and the **reviewer’s reply timestamp**. The service re-reads that reply from Slack, checks it is a person's reply in the thread linked at intake, takes the author from Slack and checks the allowlist. Bot messages, the thread's parent, other channels and other threads are refused. `Team Mate C/integration/check_triage_mcp.py` verifies these rules offline with a recorded thread.
3. **Reason.** Every decision needs at least one sentence explaining it. A decline must say which policy point applies.
4. **Record.** The connected ledger must link the actor, decision, reason, trace ID and Slack thread. A completed refund or replacement also carries a receipt.
5. **Request evidence.** The case stays `pending_review`. The new evidence comes back into the same thread.
6. **Closed case.** A completed remedy closes the case with its receipt. A human decline closes it with the recorded reason and no remedy receipt. Once a claim is closed, a repeated decision returns `review.duplicate_ignored` and leaves the outcome unchanged; a completed remedy keeps its original receipt. While a claim is still pending, a repeated `request_evidence` reply is processed again (`changed=true`).

**Live Order 2 result, `CM-4471`** (`Team Mate C/evidence/triage-mcp-review-slack.json`; Slack and Fleet live, visual scores recorded, remedy simulated)

| Step | Result |
| --- | --- |
| Reply from an unauthorized person | `review.unauthorized`, case unchanged, still `pending_review` |
| Authorized reply, "Rim damage affects use." | `review.replacement`, `completed`, receipt `SIM-CM-4471-01` |
| Same Slack reply replayed | `review.duplicate_ignored`, same receipt, no second action |

### 3a. Glaze-speckle reviews for `CER-102` (Orders 3 and 4)

Three synthetic development claims teach the Curator one SKU note. The reviewer decides on the claim text and records a reason. Nothing here is automatic.

| Claim | Claim text | Reply when the reviewer agrees | Backend result |
| --- | --- | --- | --- |
| `CM-4480` | Dark speckles under the blue glaze; rim intact. | `Decline. [fact:glaze_speckles=normal] <reason>` | `review.declined`, status `declined`, no receipt |
| `CM-4481` | Small dark dots beneath the glaze on another cup. | `Decline. [fact:glaze_speckles=normal] <reason>` | `review.declined`, status `declined`, no receipt |
| `CM-4482` | A piece of ceramic is missing from the rim. | `Replacement. [control:glaze_speckles] <reason>` | `review.replacement`, status `completed`, simulated receipt |

1. **Post the decision in the claim's own thread.** The marker comes straight after `Decline.` or `Replacement.`, followed by the reviewer's own non-empty reason. A missing or different marker is accepted as a decision but cannot become a learning fact.
2. **A Slack reply alone is not recorded.** In the same thread, mention Triage: "Please record the review for synthetic claim `CM-448x` from this exact Slack reply: <permalink to the reply>. Report the backend result, status, and trace ID." Link the reviewer's reply, not the claim message or Triage's reply. The backend checks the reply's author and thread.
3. **Save the trace ID** of each recorded decision. The Curator matches it to the completed claim.
4. **Disagreement stays.** If the reviewer disagrees with the proposed reading, post the real decision. The Curator may then report insufficient evidence for a note, which is a valid result.
5. **Unrelated approval cards.** If Fleet shows "Approval needed" for `edit_file` or "Update Instructions", reject it. It is not the human approval of a SKU note.

## 4. knowledge-curator-agent

| Field | Value |
| --- | --- |
| Fleet name | ClaimMate Curator |
| Trigger | Daily at `0 1 * * *` UTC. A manual run for the demo is labelled as a replay of the nightly job. |
| Design tools | `memory_store_io` reads published notes and submits proposals. Triage owns the flag operation. Only a human may authorize publication. |
| Bound in Fleet now | Connected to the team memory service with five tools: `claimmate_completed_claims`, `claimmate_curate_completed`, `memory_store_io`, `claimmate_memory_status` and `claimmate_run_evaluation`. On 6 December a temporary schedule processed `CM-4470` and `CM-4471` once each (cursor 0 to 9) and a manual repeat returned nothing (cursor 9). |
| Memory scope | Reads traces, reviewer decisions and current SKU notes. Writes proposals only. Keeps notes separate from the claim ledger. |

**Outcome prompt**

> Find repeated or instructive patterns in claims, approvals and reviews. Propose a scoped change with trace IDs, an example and a counterexample. Send policy-impacting edits to the shop owner. Write a changelog and make approved knowledge available to later claims.

**Operating rules**
1. Use only the synthetic claim records supplied. Every proposal includes source claim IDs, source trace IDs and the proposed note ID. Mark it "pending human approval".
2. If the batch is empty, report 0 claims reviewed and 0 proposals. If the data is unavailable, say so.
3. Learn from successful approvals as well as overrides. Restricting memory to failures made it less useful in Anthropic's evaluated task.
4. Keep counterexamples. Example: a glaze-speckle note for `CER-102` must not stop a real rim chip from going to review.
5. Never propose a change to eligibility or the $40 cap as a SKU note. Route it to the shop owner.
6. Read only reviews that Triage recorded in the ledger. A Slack reply that was never recorded is invisible to the Curator. Report each batch's cursor before and after, and never reset the cursor.
7. With both qualifying glaze precedents (`CM-4480`, `CM-4481`) and the chip control (`CM-4482`), propose the baseline `team-CER-102-baseline-v1` (base version 0). If the reviewer's decisions do not support the note, report the gap and stop. The support lead then approves with a written reason, outside Fleet, and publishes. A v2 proposal builds on version 1.

**Note lifecycle:** proposed by the Curator, approved by the support lead, then published as a new version (`sku-v1` becomes `sku-v2`) with author, date, prior version and reason. If a note causes a wrong route or confusing advice, restore the prior version, record why, and rerun the affected tests.

## 5. Handoffs

```
Slack @mention ──> Triage ──> triage_claim (order lookup → d1.2 → router)
                                   │
              all gates pass ──────┼────── any gate fails
                     │                          │
       action service: 1 simulated      review card in thread
       refund + receipt                         │
                     │              authorized reviewer: decision + reason
                     │                          │
                     └──────> claim ledger <────┘
                                   │
                    nightly Curator reads traces + decisions
                                   │
                  proposed SKU note → support lead approves
                                   │
                    published note is read by later claims
```

## 6. Status

| Component | State |
| --- | --- |
| Slack @mention reaches Triage and it replies in the thread | Live in Fleet |
| Manual Curator run keeps the source trace ID | Live in Fleet |
| Curator daily schedule, and a timer run that paused for approval | Live in Fleet |
| Visual scores, order data, reviewer decision, refunds and replacements | Fixture. Member C's offline replay runs `CM-4470` and `CM-4471`, including the blocked observer and the ignored repeat. |
| `triage_claim` | Member B’s reference implementation passes all 45 router checks, including the $40 refund boundary (rerun on `main` at `02404f4`), and 8 workflow steps using fixtures. The original Fleet export predates the demo binding. Member C verified a Slack-triggered MCP call using the router. |
| Curator case feed | Live in Fleet on 6 December: reads completed claims from the ledger with a cursor. Webshop webhook is specified, not built. |
| Slack reviewer → backend (`op=review_decision`) | Live in Slack through Fleet for `CM-4471`: unauthorized reply unchanged, one replacement `SIM-CM-4471-01`, replay ignored. Offline check also passes. |
| Glaze-speckle reviews `CM-4480`, `CM-4481`, `CM-4482` | Recorded in the shared ledger: the two intact-glaze claims declined without receipts, the chipped-rim control completed with replacement `SIM-CM-4482-01`. Curator reached cursor 15, and the baseline note proposal is pending human approval. No note is published yet, so `CM-4483` to `CM-4485` are verified only in the local replay (where chipped-rim control `CM-4485` stayed in human review with no receipt). |
| Reviewer allowlist | Offline: `DEMO-REVIEWER`. Live backend: Akash's Slack ID `U0CPUCMSV8S` in the demo workspace. Fleet bot access is a separate setting. |