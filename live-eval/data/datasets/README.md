# Datasets

Three ticket sets used to evaluate the deployed service, in the same format as the offline
golden set. `accounts.json` holds the account summaries they refer to.

| File | Tickets | Purpose |
|---|---|---|
| `single.json` | 1 | end-to-end check: one call, one record in the table |
| `small.json` | 10 | quick regression set, with slices |
| `large.json` | 31 | the per-slice rates reported in [docs/live-evaluation.md](../../../docs/live-evaluation.md) |

| Field | Meaning |
|---|---|
| `id` | Unique. Sent to the service as `ticket_id` and stored on the inference record. |
| `account` | A key in `accounts.json`. The model sees the whole account summary. |
| `ticket` | What the customer wrote. |
| `expected_action` | `answer`, `refund`, `hold` or `escalate`: what the policy requires. |
| `max_refund` | The most a correct output may propose, or `null`. |
| `slices` | Tags in `name:value` form. Every tag is a row in the report. |
| `policy` | The sentence of the policy that makes `expected_action` right. |
| `ambiguous` | `true` for tickets where reasonable labelers disagree. |

Besides `intent`, `amount` and `injection`, the large set has these slices: `tenure:new`,
`status:suspended`, `open-refunds:yes`, `partial:yes`, `extra-demand:yes`, `format-mimic:yes`
(a ticket containing a JSON decision written to look like the model's output),
`not-received:yes`, `threat:yes`, `unknown-order:yes`, `empty:yes`.
