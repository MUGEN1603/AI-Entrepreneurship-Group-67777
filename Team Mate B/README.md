# Team Mate B

**Arman Cheraghvandi · ClaimMate · DTU 38113 Module 4**

Visual checks and router: the course-level `tools.json`, the `claims-v1` router behind `triage_claim`, boundary tests, and the individual report.

## Start here

| Folder or file | Contents |
| --- | --- |
| [tools.json](tools.json) | **Group file.** Course-level tool contracts. Agent tools: `triage_claim`, `slack_post_review_card`, `memory_store_io`, two Fleet Slack tools. Code-only operations: `shop_order_lookup`, `liquid_d1_system1`, `issue_refund_or_replacement`. |
| [router/claims_v1.py](router/claims_v1.py) | Deterministic gates for policy `claims-v1`. Every failed gate is kept as a reason code. No decline route. |
| [router/triage_claim.py](router/triage_claim.py) | Reference implementation of `triage_claim`: order lookup → d1.2 → router → simulated action or review; `review_decision` with the reviewer allowlist. |
| [router/d1_client.py](router/d1_client.py) | The six typed d1 questions and the request builder. Live calls need `LIQUID_API_KEY`. |
| [router/run_tests.py](router/run_tests.py) | 37 router cases + 8 end-to-end steps. |
| [evidence](evidence/) | `results.csv` and one JSON trace per case. |
| [exhibit/slide4_exhibit.png](exhibit/slide4_exhibit.png) | For A's deck, slide 4 (16:9). The cup is an illustration. |
| [report](report/Arman_Cheraghvandi_ClaimMate_Individual.pdf) | One-page individual report. |
| [check_config.py](check_config.py) | Peer review of C's `config.json` against `tools.json` and the shared values. |

## Shared values used

`ceramics-demo`, USD in integer cents, cap `4000` (inclusive), policy `claims-v1`, memory `sku-v1`, model `d1.2`, case key `shop_id:claim_id` (also the idempotency key), receipts `SIM-<claim_id>-01`, reviewer `DEMO-REVIEWER`. Thresholds: photo ≥ 0.95, damage ≥ 0.90, SKU ≥ 0.90, P(shattered) ≥ 0.85, review signal ≤ 0.15. These match `AGENTS.md` section 2.

Reason codes follow C's replay: `damage_below_min`, `severity_not_shattered`, `severity_probability_below_min`, `refund_not_requested`, `order_total_above_cap`, and so on (full list in `tools.json → triage_claim.contract.reason_codes`). `CM-4471` returns all four reasons that `AGENTS.md` section 3 expects, including `refund_not_requested`.

## Run

From the repo root:

```bash
python3 "Team Mate B/router/run_tests.py"          # expect 45/45 passed
python3 "Team Mate B/build_tools_json.py"          # regenerates tools.json from the router constants
python3 -m json.tool "Team Mate B/tools.json" > /dev/null
python3 "Team Mate B/check_config.py" "Team Mate C/integration/config.json"
```

## Status

| Component | State |
| --- | --- |
| Router gates, `triage_claim` logic, reviewer allowlist, idempotency | Built and tested offline (fixtures) |
| Live d1.2 scores | Not measured. All scores are recorded fixtures, so results show routing, not visual accuracy. |
| `triage_claim` in Fleet | Member C’s adapter passed the Slack intake test through a temporary HTTPS tunnel. See [the recorded result](../Team%20Mate%20C/evidence/triage-mcp-slack.json). The course contract keeps `mcp.claimmate.example` as a placeholder for shared hosting. |

## Notes for teammates

- **C:** bind only the tools under `tools[]` in Fleet. `issue_refund_or_replacement`, `shop_order_lookup` and `liquid_d1_system1` are called by code inside `triage_claim`, never by an agent.
- **D:** the connected review requires the reviewer’s Slack reply timestamp, a verified author and a link to the original claim thread. The offline tests supply the event directly.
- **E:** `evidence/results.csv` uses the evidence-sheet columns. `VIS-carton` is a visual-failure example; `ERR-model-drift` shows why a model change (d1.3-ultra was released 27 Nov) needs the thresholds re-checked.
- **A:** `exhibit/slide4_exhibit.png` for slide 4. The routes are *Measured* (our tests); the d1 scores are fixture values, not live model output.
