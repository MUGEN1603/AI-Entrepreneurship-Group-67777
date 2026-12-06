# Learning a product quirk without turning overrides into policy

**Govind Nair | s252719 | DTU 38113 - Module 4 - Section E**

**Design choice.** My Section E contribution makes shop learning explicit, scoped and reversible. A CER-102 product note may improve a reviewer's evidence, but an override does not automatically become policy. The curator proposes; a different authorized human publishes. This separates the decision on one claim from knowledge that can influence later claims.

**Organizations and a shared record.** The systems-of-record argument in Horowitz and McGuiness [1] connects operational facts with meaning, authority and feedback. In ClaimMate, a trace records what happened, a reviewer records the reason, and a published note records what the shop accepts as reusable knowledge. Keeping these records linked makes the human-agent handoff inspectable rather than leaving its authority implicit.

**Typed judgments and a fixed circuit.** Laabs [2] places narrow model judgments inside a code-controlled decision. I preserve that separation: the USD $40 cap and other refund gates remain deterministic. A factual memory publication cannot alter eligibility, a payment balance or a denial permission. Failed gates continue to require human review, even when the product reference becomes more informative.

**Memory and coordination.** Anthropic [3] finds that restricting memory to failures can weaken its benefit on the evaluated task. The curator therefore considers salient successes and overrides, while checking original traces and a distinct counterexample. Chase's knowledge factory [4] motivates separate procedure, product knowledge and data-access guidance; current balances are queried, not remembered. Imas, Koh and Legg [5] emphasize complementary capabilities and coordination. Here agents retrieve and consolidate evidence, while people retain product interpretation and publication authority. These connections cover the organization, judgment-circuit, memory and coordination themes of Module 4.

**Executed evidence.** The synthetic development traces T-GLAZE-1 (CM-D07) and T-GLAZE-2 (CM-D08) support a scoped normal-speckle note. T-RIM-1 (CM-D03) preserves a genuinely chipped rim as the control. A simulated lead publishes v2 after the curator's publication attempt is rejected. With unchanged inputs and fixed model answers, four separate held-out cases retrieve targeted guidance under v2 versus none under v1; all four still require review, including both chip controls. The 24-case replay matches every reference route, with 0 unsafe approvals among 21 reference-review cases. All 56 policy/integration scenarios pass. Rollback restores v1 content as an audited v3 in an isolated copy.

**Limit and implication.** These are executed software checks on authored fixtures, not a real-photo accuracy study or independently labeled human experiment. Human review time, rationale quality and merchant value remain unmeasured. The defensible result is narrower: the shop can accumulate reviewable product knowledge while keeping the decision rights and failure path intact.

- [[1] Horowitz, B. and McGuiness, M. (2026). Databricks & the Future of the Firm. a16z.](https://a16z.com/databricks-the-future-of-the-firm/)
- [[2] Laabs, A. (2026). Don't Call It a Decision Model. TypeSafe AI.](https://typesafe.ai/blog/dont-call-it-a-decision-model)
- [[3] Anthropic (2026). The components of agent memory.](https://www.anthropic.com/research/components-of-agent-memory)
- [[4] Chase, H. (2026). How to build a knowledge factory. LangChain.](https://www.langchain.com/blog/knowledge-factory)
- [[5] Imas, A., Koh, A. and Legg, S. (2026). The Economics of Intelligence. Google DeepMind Institute.](https://institute.deepmind.com/essays/the-economics-of-intelligence/)

AI use: ChatGPT assisted implementation, synthetic fixtures, validation and drafting. Evidence is labeled by provenance.
