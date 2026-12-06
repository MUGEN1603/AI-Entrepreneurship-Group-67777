# Authoritative data and memory

| Data | Current authority | Use |
| --- | --- | --- |
| Paid amount, currency, delivery, remaining refundable balance, prior remedy | `shop_order_lookup(shop_id, order_id, line_id)` | Read at intake and immediately before every action. Fail to review when unavailable. |
| Claim status, actor, trace, action key and receipt | Guarded claim/action ledger | Resolve repeats and uncertain completion using the original stable action key. |
| Product reference, approved SKU note, scope and provenance | Section E canonical memory store | Retrieve only the authenticated shop and matching SKU. Include retrieved version in every downstream trace. |
| How to perform the work | Versioned `SKILL.md` | Procedures, handoffs, failure behavior and human authority. |
| Where to obtain facts | This file and tool contracts | Pointers and query specifications; never a cached customer balance. |

The packaged Python router and action service are executable simulators for integration checks. They do not call Liquid, a webshop, Slack or a payment provider. The MCP server exposes only memory and evaluation tools. Live integration supplies the current facts through the team's existing B/C interfaces.

The memory database is separate from the claim/action ledger. Readable Markdown is regenerated from canonical revisions. Filesystem administrators can edit local files and databases; role enforcement is at the service boundary, not a claim of tamper-proof storage against the host administrator.

