# Architecture

The system runs in four stages. They share one decision: given a support ticket and the
customer's account summary, choose `answer`, `refund`, `hold` or `escalate` under a refund
policy ($50 automatic, $200 with approval). The first three stages measure and ship a single
LLM call that makes that decision. The fourth gives an agent the tools to carry it out.

## The triage call

`offline-eval/system/triage.py` (deployed unchanged as `service/src/system/triage.py`) is one
model call in three steps:

```
render  ->  the policy, the account summary and the ticket become a prompt
sample  ->  one Gemini call, asking for JSON
parse   ->  {"action", "refund_amount", "rationale"}, or "malformed"
```

`policy_in` chooses where the policy goes: in the user text beside the ticket, or as the
system instruction. Malformed output is a result that gets scored, never a dropped sample.

## Stage 1: offline evaluation

```mermaid
flowchart LR
    golden["golden/golden.json<br/>70 tickets, expected action,<br/>max refund, slice tags"] --> record
    record["record.py<br/>runs x tickets -> Gemini"] --> fixtures[("fixtures/condition/run-k.jsonl")]
    fixtures --> judge["judge.py<br/>3-question rubric -> Gemini"]
    judge --> fixtures
    fixtures --> score["score.py<br/>never calls a model"]
    score --> report["per-slice table, noise floor,<br/>verdict per slice"]
```

- **Recording is resumable.** A call already in a fixture file is never made again, so rate limits and daily caps don't cost data.
- **Scorers** are plain functions `(ticket, output) -> True | False | None`, registered by name: right action, amount within policy and supported by the ticket text, parsed output, no refund above the cap, and the judge's verdict.
- **Noise floor**: for each slice, the best run minus the worst run of the same condition. A comparison between conditions only counts as `helped` or `hurt` when the gap is larger than that.

## Stage 2: the service

```mermaid
flowchart LR
    caller["Caller<br/>x-api-token header"] -->|"POST /triage"| gw["API Gateway<br/>HTTP API, optional throttle"]
    gw --> fn["Lambda<br/>FastAPI app via Mangum"]
    fn -->|"render, sample, parse"| gemini["Gemini"]
    fn -->|"one item per call"| ddb[("DynamoDB<br/>triage-inferences")]
    fn -->|"INFERENCE log line"| cw["CloudWatch Logs"]
```

| Route | Auth | Purpose |
|---|---|---|
| `GET /` | open | health check and function metadata (build, cold start, init time) |
| `GET /docs` | open | Swagger UI |
| `POST /triage` | token | one triage decision, plus cold-start and timing metadata |
| `POST /chat` | token | one plain chat turn with the model |

**The inference record.** Partition key `day`, sort key `time#request_id`, so a day's rows come
back in order from a single query. Each item holds the request ID, route, build, model,
`policy_in`, `ticket_id`, action, refund amount, whether the output parsed, any error,
`latency_ms`, `elapsed_ms` and `cold_start`. **It holds no ticket text and no model reply.** A
failed table write is logged and never fails the request.

**Builds.** `deploy.sh` stamps every deployment with a `BUILD` identifier (UTC date and time).
It is returned on every response and stored on every record, so results can always be tied to
the code that produced them.

## Stage 3: live evaluation

```mermaid
flowchart LR
    datasets["datasets/*.json<br/>1, 10 and 31 tickets"] --> rec["record.py<br/>sends ticket_id with each ticket"]
    rec -->|"POST /triage"| svc["deployed service"]
    svc --> ddb[("DynamoDB")]
    ddb -->|"one day's rows"| score["score.py --day"]
    datasets -->|"expected action + slices"| score
    score --> out["right-action rate per slice,<br/>missing and errored tickets listed"]
```

Scoring reads what the deployed service recorded, not what the client received. Rows are
matched to tickets by `ticket_id`. Missing rows and provider errors count as incorrect and are
listed by ID. An evaluation that mixes builds or prompt conditions, or has duplicate ticket IDs,
is rejected rather than silently pooled.

## Stage 4: the agent

```mermaid
flowchart LR
    client["Client"] -->|"POST /tickets"| api["api Lambda"]
    reviewer["Human reviewer"] -->|"POST /approvals/id"| api
    api -->|"async invoke"| worker["worker Lambda<br/>runs.advance"]
    api --> approvals[("approvals")]
    worker --> loop["agent loop<br/>Gemini function calling"]
    loop -->|"tools/call, customer set by the program"| orders["orders server"]
    loop -->|"tools/call"| payments["payments server"]
    worker -->|"after approval: issue_approved_refund"| payments
    worker --> runs[("runs")]
    payments --> refunds[("refunds")]
```

**Lambda functions.** `api` takes tickets, run status requests and approval decisions. `worker`
advances one run and invokes itself again if the run isn't finished before its time limit.
`orders` and `payments` are the two tool servers.

**Tool servers.** The orders and payments servers speak a minimal, stateless Model Context
Protocol over JSON-RPC (`server/discover`, `tools/list`, `tools/call`). Each request carries the
protocol version and the customer it is on behalf of in `_meta`. The program sets the customer
from the ticket, and the model cannot change it.

**The agent loop** (`src/agent/loop.py`, no agent framework) discovers each server's tools,
declares only those on an allow list, and validates every call against its declaration before
sending it. Unknown tools, missing arguments and wrong types come back to the model as results
rather than exceptions.

**Where the rules live.**

| Rule | Enforced by |
|---|---|
| Refunds over $50 need a person | payments server refuses; the run creates an approval and waits; `issue_approved_refund` is never declared to the model |
| Only the customer's own orders and charges | `caller()` in each server, from `_meta` set by the program |
| Never more than the refundable balance, only captured charges | payments server |
| One refund per charge, however often it is requested | conditional write of `refund:<charge_id>` (`put_if_absent`) |
| One decision per approval | versioned conditional update; the first decision wins |
| Claims of duplicates, prior approval or VIP status are not proof | system prompt, backed by the server rules above |

**Durable runs.** A run is a row rewritten after every step, holding its status, step count,
token count and conversation. Any invocation can continue it. Budgets on steps, tokens and
time end a run as `stopped:steps`, `stopped:tokens` or `stopped:time` instead of letting it
loop. A run waiting for approval is just a row with status `waiting`.

**Crash testing.** With `CRASH_AFTER_EFFECT=issue_refund`, the worker exits immediately after
a refund succeeds and before the step is checkpointed: the worst moment for a side effect. The
resumed run repeats the call, and the idempotent write returns the original refund.

**Storage.** `src/store.py` exposes the same few operations, including versioned conditional
updates, over DynamoDB when deployed and SQLite locally, so the whole agent runs and is tested
on a laptop.
