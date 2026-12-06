# Sources and verification scope

## Project specifications

1. **ClaimMate Five-person project plan**, supplied PDF, pp. 2, 4, 6-9, 11-13. Section E ownership, human authority, memory structure, evaluation and individual-page requirements. This is the controlling plan for this package.
2. **Module 4 Project Master Playbook - ClaimMate (4-Person Team)**, supplied PDF, pp. 3-7. Earlier architecture and example. The supplied copy ends during `config.json`. Where the plans differ, use the complete five-person plan: `review_signal`, human-approved publication, and 01:00 UTC scheduling.

The attached lecture PDFs are weeks 1-9. The plan's links to the later November lecture copies were not accessible. The one-page report uses the primary readings named by the plan and links the four topic areas; exact DTU Learn reading-list membership was not independently verified.

## Primary readings

- Ben Horowitz and Michael McGuiness (27 October 2026), **Databricks & the Future of the Firm**. https://a16z.com/databricks-the-future-of-the-firm/ . Supports the design interpretation that shared records need state, meaning, authority and feedback.
- Allie Laabs, TypeSafe AI (3 November 2026), **Don't Call It a Decision Model**. https://typesafe.ai/blog/dont-call-it-a-decision-model . Typed model judgments form part of a circuit; known business rules stay in code.
- Anthropic (6 November 2026), **The components of agent memory**. https://www.anthropic.com/research/components-of-agent-memory . Supports cross-session consolidation and including salient successes as well as failures. Its benchmark results are not ClaimMate results.
- Harrison Chase, LangChain (21 November 2026), **How to build a knowledge factory**. https://www.langchain.com/blog/knowledge-factory . Separates skills, business knowledge and data-access guidance; uses flags and a curator with source traces.
- Alex Imas, Andrew Koh and Shane Legg, Google DeepMind Institute (29 October 2026), **The Economics of Intelligence: How and when does AGI lead to economic transformation?** https://institute.deepmind.com/essays/the-economics-of-intelligence/ . The report applies the argument about complementary capabilities and coordination to human reviewers and agents.

## Platform documentation checked 5 December 2026

- Fleet skills: https://docs.langchain.com/langsmith/fleet/skills . Agent Skills format and portable `SKILL.md` resources.
- Fleet native export layout: https://docs.langchain.com/langsmith/fleet/webhooks . `skills/<name>/SKILL.md`; export webhook direction is outward from Fleet.
- Fleet remote MCP: https://docs.langchain.com/langsmith/fleet/remote-mcp-servers . Remote service owns authorization; configured authentication headers accompany discovery and calls.
- Fleet schedules: https://docs.langchain.com/langsmith/fleet/schedules . Schedules use UTC.
- LangSmith dataset import: https://docs.langchain.com/langsmith/manage-datasets-in-application . Supports CSV and JSONL dataset imports.
- Official MCP Python SDK: https://github.com/modelcontextprotocol/python-sdk . This delivery uses the installed/tested `mcp==1.29.0` and `uvicorn==0.52.1` for the optional HTTP service.

## Interpretation of evidence

All case descriptions, model scores, merchant references and demo human actors supplied with this package are synthetic. Counts from executed code are real execution results on those fixtures. The package contains no observed merchant interviews, paid-model measurements, real photographs, completed independent human labeling or timed human productivity study. Missing measurements are retained explicitly. A successful fixture suite is not evidence that the visual model or business case is validated.

