# Keeping one claim traceable

Gaurav Devkinandan Pandey · Member C, Fleet and integration · DTU 38113, Module 4

## Design choice

I used the pair `shop_id` and `claim_id` to identify a case across intake, review and curation. A Slack parent-message reference identifies the conversation, trace IDs identify executions, and the receipt identifies the completed remedy. A later reviewer or curator can open a fresh execution and still find the same case. The ledger can then answer who decided, why they decided it and whether the remedy has already completed.

## Connections to the readings

Horowitz and McGuiness describe a system of record that gives agents business context, permissions and feedback [1]. In ClaimMate, order facts, policy version, route and action evidence belong with the claim. TypeSafe AI's split between narrow judgments and code-controlled decisions [2] led me to record the visual result separately from the rule that routed the case. Anthropic's distinction between transcripts and consolidated memory [3] informed the Curator design. A source trace can support a proposed product note and make it reviewable. Chase's knowledge factory [4] shaped the handoff from a completed review to a scheduled Curator that can suggest a change for human approval.

## Evidence and limits

In the offline replay, `CM-4471` reached human review. The script blocked an unauthorized test identity, recorded a replacement because rim damage affects use, and returned `SIM-CM-4471-01` when the action was repeated. There was one completed simulated replacement in 11 events. In Fleet, a Slack mention returned the same claim ID, a manual Curator test preserved the source trace ID, and a timer run paused a proposed instruction change for approval. The replay uses fixed visual scores and resets its ledger each run. The next connected test is to call the real demo backend from Slack and check the same claim and receipt across repeated requests in its persistent ledger.

## References

1. [Horowitz, B. and McGuiness, M. (2026). Databricks & the Future of the Firm. a16z.](https://a16z.com/databricks-the-future-of-the-firm/)
2. [TypeSafe AI. (2026). Don't Call It a Decision Model.](https://typesafe.ai/blog/dont-call-it-a-decision-model)
3. [Anthropic. (2026). The components of agent memory.](https://www.anthropic.com/research/components-of-agent-memory)
4. [Chase, H. (2026). How to build a knowledge factory. LangChain.](https://www.langchain.com/blog/knowledge-factory)
