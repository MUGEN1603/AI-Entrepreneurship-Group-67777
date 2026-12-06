# What should a shop remember from a claim?

Govind Nair · s252719 · DTU 38113 · Module 4 · Section E

On a blue CER-102 cup, dark speckles under intact glaze can be normal. A piece missing from the rim is damage. Reusing a reviewer’s decision could save time, but the next cup might have both speckles and a chip. I chose to save a product note that records the supporting evidence, the exception and who approved it.

## Who gets to change what?

Horowitz and McGuiness [1] argue that agents need a shared record of business decisions. I linked each proposed note to the original claim and review traces so a support lead can inspect the reasons. Following Laabs [2], I left refund eligibility and the $40 order limit in code. A note cannot change either.

Anthropic’s work on memory [3] prompted me to retain successes as well as exceptions. Following Chase [4], I store product facts separately from procedures and query the current refund balance at intake. Imas, Koh and Legg [5] emphasize coordination. That led me to give each participant a distinct role. Curator proposes, a support lead approves and Triage records the version it used.

## What changed in the local test?

Two synthetic reviews, T-GLAZE-1 and T-GLAZE-2, supported the note. T-RIM-1 supplied the counterexample. The service refused Curator’s attempt to publish. A simulated support lead approved the revision.

**v1 · General guidance** — Inspect the rim and body. There is no product-specific guidance on the glaze.

**v2 · CER-102 only** — Speckles under intact glaze can be normal if they match the product reference. A chipped rim still needs review.

With identical recorded scores, glaze guidance reached 0 of 4 held-out cases at v1 and 4 of 4 at v2. All four stayed in review, including both chipped rims. A rollback restored v1 content as an audited v3. This tests what evidence reviewers receive. It does not measure visual accuracy or time saved.

## What did the team verify live?

On 6 December a temporary Fleet schedule picked up two completed test claims once each. A repeat found none. Gaurav’s record shows an operator rejected an unrelated edit on both runs. A later preview excluded three pending claims. Live publication and retrieval of the note remain unverified.

[Note change](../evidence/release/memory_change.diff) · [Held-out comparison](../evidence/team_integration/reference_regression/learning_comparison.json) · [Fleet record](../../Team%20Mate%20C/evidence/fleet-slack-2026-12-06.json)

## References

1. [Horowitz & McGuiness. Databricks & the Future of the Firm. a16z, 2026.](https://a16z.com/databricks-the-future-of-the-firm/)
2. [Laabs. Don’t Call It a Decision Model. TypeSafe AI, 2026.](https://typesafe.ai/blog/dont-call-it-a-decision-model)
3. [Anthropic. The components of agent memory. 2026.](https://www.anthropic.com/research/components-of-agent-memory)
4. [Chase. How to build a knowledge factory. LangChain, 2026.](https://www.langchain.com/blog/knowledge-factory)
5. [Imas, Koh & Legg. The Economics of Intelligence. Google DeepMind Institute, 2026.](https://institute.deepmind.com/essays/the-economics-of-intelligence/)

ChatGPT assisted with implementation, test cases, validation and drafting.
