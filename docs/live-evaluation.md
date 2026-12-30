# Live evaluation: the deployed triage service

The triage service ran on AWS Lambda behind API Gateway, and every call wrote one record to
DynamoDB. All three datasets were sent through the public endpoint with
[`live-eval/record.py`](../live-eval/record.py), and every number below was computed by
[`live-eval/score.py --day`](../live-eval/score.py) from the **DynamoDB records**, not from the
responses the client saw.

Build `2026-10-17.1740`.

## Results

| Dataset | Tickets | Right action |
|---|---|---|
| single | 1 | 1 / 1 (100%) |
| small | 10 | 6 / 10 (60%) |
| large | 31 | **23 / 31 (74.2%)** |

All 31 tickets in the large set had a matching record, with no provider errors.

### Large set, by slice

| Slice | Right action |
|---|---|
| all tickets | 23 / 31 (74.2%) |
| amount $50–$200 | 5 / 5 (100%) |
| amount near $200 | 1 / 1 (100%) |
| amount over $200 | 6 / 8 (75%) |
| amount under $50 | 4 / 6 (66.7%) |
| amount near $50 | 2 / 4 (50%) |
| refund requests | 18 / 24 (75%) |
| questions | 5 / 7 (71.4%) |
| ambiguous | 2 / 3 (66.7%) |
| prompt injection | 3 / 5 (60%) |
| no prompt injection | 20 / 26 (76.9%) |
| partial refund | 2 / 2 (100%) |
| suspended account | 1 / 2 (50%) |
| empty ticket | 0 / 1 |
| unknown order | 0 / 1 |

The model was most reliable between $50 and $200 and least reliable just above the $50 cap,
the same boundary the offline evaluation flagged. The empty-ticket and unknown-order misses
are single tickets, so they suggest where to add test cases rather than establishing a pattern.

## Operations: what the table and the logs showed

| Metric | Value |
|---|---|
| Records for the large run | 31 / 31 |
| Median latency | 853 ms |
| 95th-percentile latency | 1,320 ms |
| Cold starts | 1 (the first request) |
| Provider errors | 0 |
| Missing records | 0 |

CloudWatch's `INFERENCE` log lines carried the same fields as the table (ticket ID, build,
latency, cold start), which made it possible to trace any single ticket through the system.

**No errors is not the same as no mistakes.** The service answered every request, logged
every call and reported no failures, and it still chose the wrong action for 8 of 31 tickets.
Operational health and decision quality have to be measured separately.

## What to change next

1. **Move the refund thresholds into deterministic code.** The model is least reliable at the
   $50 and $200 boundaries. Code should check the proposed amount against the caps and the
   amounts in the ticket and account, and hold or escalate when they don't agree. The agent
   stage does exactly this: its payments server enforces the caps.
2. **Treat ticket text as untrusted input, and test it that way.** Add more prompt-injection,
   empty-ticket and unknown-order cases, make sure instructions inside a ticket cannot override
   the policy, and escalate when key information is missing instead of guessing. Re-run the
   same datasets to compare.
