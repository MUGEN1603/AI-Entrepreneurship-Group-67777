# Keeping one claim traceable

Gaurav Devkinandan Pandey · Member C, Fleet and integration · DTU 38113, Module 4

## Design choice

I used the pair `shop_id` and `claim_id` to identify a case across intake, review and curation. A Slack parent-message reference identifies the conversation, trace IDs identify executions, and the receipt identifies the completed remedy. A later reviewer or curator can open a fresh execution and still find the same case. The ledger can then answer who decided, why they decided it and whether the remedy has already completed.

## Connections to the readings

Horowitz and McGuiness describe a system of record that gives agents business context, permissions and feedback [1]. In ClaimMate, order facts, policy version, route and action evidence belong with the claim. TypeSafe AI's split between narrow judgments and code-controlled decisions [2] led me to record the visual result separately from the rule that routed the case. Anthropic's distinction between transcripts and consolidated memory [3] informed the Curator design. A source trace can support a proposed product note and make it reviewable. Chase's knowledge factory [4] shaped the handoff from a completed review to a scheduled Curator that can suggest a change for human approval.

## Evidence and limits

In the connected Fleet and Slack test, `CM-4471` went to human review. An unauthorized reply left it pending. The authorized reviewer chose replacement because rim damage affects use. Replaying the reply returned the same receipt, `SIM-CM-4471-01`. A separate Slack test for `CM-4470` returned one simulated refund and reused its receipt on replay. The claim and trace IDs linked both threads to the persistent ledger. These tests used synthetic claims, recorded visual scores and simulated remedies.

## References

1. [Horowitz, B. and McGuiness, M. (2026). Databricks & the Future of the Firm. a16z.](https://a16z.com/databricks-the-future-of-the-firm/)
2. [TypeSafe AI. (2026). Don't Call It a Decision Model.](https://typesafe.ai/blog/dont-call-it-a-decision-model)
3. [Anthropic. (2026). The components of agent memory.](https://www.anthropic.com/research/components-of-agent-memory)
4. [Chase, H. (2026). How to build a knowledge factory. LangChain.](https://www.langchain.com/blog/knowledge-factory)
