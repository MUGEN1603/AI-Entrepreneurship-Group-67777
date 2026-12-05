# ClaimMate team handoff

Member C's course configuration is [`integration/config.json`](integration/config.json). The two native Fleet exports and readable prompts are under [`agents/`](agents/). The group should place its four final course design files together at hand-in.

## Ask each teammate for these items

| Person | Give them | Ask them to deliver |
| --- | --- | --- |
| **B · Visual checks and router** | Course `config.json`, both demo case IDs and replay traces | Review the two requests against the existing [tool contract](../Team%20Mate%20B/tools.json). Confirm who will host the MCP endpoint and provide its URL and auth method when available. Provision credentials through the team's secret channel. Seed `CM-4470` and `CM-4471`. Confirm simulator-only remedies, whether visual scores are live or recorded, and how to inspect the action ledger for a repeat. Run the config checker and verify the shared bindings in Fleet. |
| **D · Human review** | Slack connectivity evidence, the `CM-4471` fixture and the planned review payload | Confirm the shared review channel, authorized test reviewer and the mechanism for a verified reviewer event. Use the reviewer procedure in [AGENTS.md](../Team%20Mate%20D/AGENTS.md). In the connected test, handle `CM-4471`, record the replacement reason, and give C the reviewer event, thread and receipt references. Show the repeat behavior. |
| **E · Memory and evaluation** | Both JSONL replays, the manual Curator result and the timer evidence | Add the course-level `SKILL.md`. Identify how Curator reads completed claims since its last successful run. The current memory read retrieves published SKU notes. Supply the two source traces for an approved SKU note, the actual `v1`/`v2` comparison and the real chipped-rim control. Return the evaluation counts and limitations to A. |
| **A · Product and pitch** | The evidence index, both trigger screenshots and the scope of each verified test | Confirm the shared GitHub, Fleet and Slack workspaces, the group submitter and backup, and the hand-in instructions in DTU Learn. Confirm the Week 10 reading. Own the pitch PDF and include measured outcomes with their fixture/live labels. |

## Message to B

> I aligned the course config with your tested order IDs, ORD-1024 and ORD-1025. Can you confirm the seeded cases, who hosts the endpoint, and where we can inspect the ledger across requests? Once it is reachable, please share the URL and auth method and check the Fleet tool bindings with me.

## Integration order

1. C binds B's tool in the shared Fleet workspace and records the known shared IDs and connection name in `config.json`.
2. C runs `CM-4471` from Slack and checks the actual tool input, returned route and review reasons in Fleet.
3. D acts using the authorized reviewer path. C compares the claim ledger, reviewer reason and simulated receipt.
4. C runs and repeats `CM-4470` with the same shop and claim IDs. B and C verify one completed action in the ledger if the clear case qualifies for a refund.
5. E links eligible connected traces to the learning-loop test. C sends the final evidence to A for the pitch.

Each person submits their own individual one-page PDF. The Member C report uses the Week 10 system-of-record theme and the trace, memory and coordination readings cited on the page. Confirm the exact Week 10 assigned item in DTU Learn before hand-in.
