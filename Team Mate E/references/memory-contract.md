# Implemented memory contract

The remote MCP tool is `memory_store_io(operation, payload)`. Identity is supplied by the server's authenticated credential, not by arguments. Every operation is scoped to one shop. Fields `role`, `actor_id`, `principal`, and `shop_id` are rejected in memory payloads. The server returns `{ok, result}` or `{ok:false, error, message}`.

| Operation | Required payload | Authority / result |
| --- | --- | --- |
| `read` | `sku`; optional `note_id`; `version` also requires `note_id` | Approved, effective notes. Historical version pinning supports replay. |
| `flag` | `flag_id`, `sku`, `summary`, `trace_ids` | Records a scoped knowledge gap. |
| `trace_append` | `trace_id`, `claim_id`, `sku`, `provenance`, `kind`, `summary` | Trusted telemetry/reviewer role. Overrides and counterexamples need a reviewer. |
| `propose` | `proposal_id`, `note_id`, `sku`, `base_version`, `kind`, `title`, `body`, `source_trace_ids`, `counterexample_trace_ids`, `example`, `counterexample`, `reason`; optional `effective_at` | Curator/support lead/owner; pending proposal with source validation and conflict detection. |
| `curate` | `sku`; optional `note_id`, `pattern_key`, `proposal_id` | Groups reviewed facts from distinct claims. Default pattern is `glaze_speckles`. Never publishes. |
| `publish` | `proposal_id`, `expected_version`, `approval_reason` | Support lead for SKU facts; shop owner for policy proposals. A different actor must approve. |
| `rollback` | `note_id`, `target_version`, `expected_version`, `reason`; optional `rollback_id` | Authorized publisher; appends a new audited revision restoring earlier contents. |
| `history` | `note_id` | Immutable revisions within this shop. |
| `export` | empty object | Rebuilds scoped Markdown/JSON from canonical records. |

`kind` for a proposal is `sku_fact` or `policy`. Publishing a policy proposal still does not patch the deterministic runtime policy; that requires the team's separately approved versioned policy release. A note remains evidence, not an action capability.

Trace `provenance` is explicitly `synthetic` or `live`. Trace kinds are `success`, `override`, `counterexample`, and `observation`. Optional trace fields include `source_ref`, `image_ref`, `model_version`, `policy_version`, `memory_version`, `occurred_at`, `fact_key`, `fact_value`, `fact_statement`, and `counterexample_for`.

The callable Python interface is `MemoryStore(path).dispatch(Principal(actor_id, role, shop_id), operation, payload)`. A trusted integration constructs `Principal`; do not derive it from a customer or model payload. Invalid operations raise a typed `MemoryOperationError`.

The official MCP protocol schema is generated from the running tool definitions and included in `integration/mcp_tool_contracts.json`. `schemas/memory_store_io.schema.json` describes supported memory operations for validation.

