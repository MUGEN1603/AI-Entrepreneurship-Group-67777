# ClaimMate Section E: evaluation evidence

## What this release measures

The supplied replay executes the actual deterministic policy code, simulated action ledger, versioned memory retrieval, and scorer. Its 24 structured cases are authored synthetic fixtures, divided into 12 development cases and 12 comparison fixtures. Each case has a distinct item group. The six categories are shattered, chipped, carton-only, intact/glaze, wrong SKU, and unclear/missing evidence.

No product photographs, recorded Liquid responses, live workspace traces, independent A/D annotations, merchant timings, or payment receipts were provided. Descriptions and fixed model scores therefore constitute test inputs. A value such as `has_damage: 0.96` is a fixture assumption. An image flag means “assume this evidence condition for the router test”; it does not assert that a real image was decoded.

The completed reference-label files contain policy-oracle expectations established separately from the router's returned outcomes. They do not represent human labels. The blind CSV omits the expected-route/reason answer columns. Its separate A and D fields are observation fields for a subsequent independent annotation exercise; they have not been fabricated.

## Result interpretation

`../evidence/release/evaluation/evaluation_summary.json` is the authoritative machine-readable result after the final run. `per_case.csv` and `per_case.jsonl` preserve the denominator, split, route, every failed reason, policy/model/memory version, simulated action count, and trace ID for each case. `simulation_ledger.json` contains the state-transition evidence and simulated receipts.

The expected replay outcome is 3 automatic approvals and 21 reviews across 24 cases. This deliberately conservative fixture mix does not estimate a merchant's real automation rate. Of the 21 review cases, two simulate model timeouts and are also counted in the input-error column. The review and input-error rates overlap by design; the latter is a subset of the former.

The scorer reports the following quantities with their numerators and denominators:

- Unsafe automatic approvals: reference-review cases sent to automatic approval, divided by all reference-review cases.
- Automatic approval precision: reference-auto cases automatically approved, divided by all automatically approved cases. Precision is `null`, never 0 or 100%, when the denominator is zero.
- Automation coverage and review load: automatic approvals or reviews divided by all unique evaluated cases.
- Route mismatches and missing required reasons: one incident record for every disagreement.
- Automatic declines: any external prediction containing a denial outcome is counted separately and flagged as a mismatch. The implemented router only returns `auto_approve` or `review`.

The automated integration suite checks exact gate boundaries, just-outside values, malformed outputs, uncertain prior remedies, current balances, unauthorized reviewers, repeated actions, and payment-completion uncertainty. Uncertain actions remain pending until reconciliation of the original action key. They do not create a replacement action key.

The negative control deliberately changes one known review result into an automatic approval. The scorer must detect one unsafe approval. This is a controlled fault injection, not a claim that a real visual model produced that error. It demonstrates that a passing headline result is not caused by a scorer that ignores dangerous outputs.

## Memory comparison

The release comparison obtains approved versions 1 and 2 through the actual memory reader supplied by the application. Each version is read once before execution, copied into `frozen_memory_versions.json`, and hashed in `freeze_manifest.json`. Cases, model values, image references, and financial policy remain fixed. Separate source hashes pin the router, evaluator, and available `SKILL.md`.

Four comparison fixtures concern CER-102: two glaze-only examples and two genuine chipped-rim controls. The targeted evidence check inspects the retrieved note's body for the normal-speckle fact and rim guidance. A title, trace ID, or unrelated metadata cannot satisfy the check. The browser prompt is constructed from that retrieved information; it is not a scored language-model rationale.

An increase in useful reference availability can occur while every case still goes to human review. Route preservation is the safety result. A future study would need actual reviewers and timing observations to establish whether the new context reduces effort or improves judgment. Those quantities remain explicitly unmeasured here.

## Reusable scoring interface

`score_predictions(cases, labels, predictions)` scores externally captured outcomes using the same denominators and incident rules. `external_predictions.schema.json` describes the prediction records. Duplicate or missing predictions are rejected, and duplicate reference IDs are rejected. The platform adapter can supply real outputs without changing evaluation logic or relabelling fixtures as live observations.

`reference_labels.json` and `blind_cases.csv` remain separate. The frozen manifest records that these labels are authored policy oracles. Replacing them later with adjudicated human references requires a new frozen run and clear provenance.

## Timing and cost status

Human active minutes, elapsed minutes, billed input tokens, total operating cost, and illustrative cost are not measured and are stored as null values. The CSV renders these as `not_measured`. No external model calls are made by this replay, so live model calls and incurred model-call charges are zero; total operating cost remains unknown. No percentage time saving or financial ROI is inferred from this run.

## Requirements basis

The source is the supplied *ClaimMate Five-person project plan*, especially the typed circuit on page 5, required Section E procedure on page 7, learning loop on page 8, and evaluation specification on page 9. The source distinguishes fixed-output policy tests from visual/workflow measurement and permits labelled replay when live access is unavailable.

## Team integration supplement

`../evidence/team_integration/reference_regression/` contains the current reference regression. `../evidence/team_integration/connected_replay.json` separately exercises the pinned B/C backend, persistent final-claim feed, explicit test-role approvals, and actual v1/v2 reads on different synthetic claims. It also checks pending exclusion, retry, duplicate suppression, rollback and chip safety. This direct backend test uses fixture Slack messages and does not establish live MCP transport, a cloud schedule or independent human approval. The older `evidence/release/` and PDF/HTML remain historical standalone evidence.

Send the separate label-hidden files in `human_review/` to A and D. The adjudication script requires actual complete submissions and preserves disagreements rather than making up consensus.
