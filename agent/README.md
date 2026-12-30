# Stage 4: the refund agent

An agent that resolves billing tickets, such as "I was charged twice for order 88213", by
calling tools on two servers, and can issue refunds. The safety-critical rules are enforced by
the payments server and the orchestrator, not by the prompt:

- refunds over $50 wait for a person
- one refund per charge, however often it is requested
- only the signed-in customer's charges
- runs that survive being killed mid-step

Written without an agent framework or a durable-execution product. Runs locally (in-process
servers, SQLite) or on AWS (four Lambda functions, API Gateway, DynamoDB).

Design: [../docs/architecture.md](../docs/architecture.md#stage-4-the-agent) ·
results: [../docs/agent-evaluation.md](../docs/agent-evaluation.md)

## Tools

| Server | Tool | Declared to the model |
|---|---|---|
| orders | `find_order`, `search_orders`, `get_order_history` | yes (read-only) |
| payments | `get_charges`, `get_refunds` | yes (read-only) |
| payments | `issue_refund` | yes; refuses over $50, over the refundable balance, uncaptured charges, other customers' charges; idempotent per charge |
| payments | `issue_approved_refund` | **never**; called by the orchestrator after a person approves |

The servers speak a minimal Model Context Protocol over JSON-RPC (`server/discover`,
`tools/list`, `tools/call`). The customer each call is on behalf of is set by the program in
`_meta`, never by the model.

## Reproduce the results (no API key)

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run check_server.py                     # 10 protocol and refund-rule checks against the payments server
uv run run_suite.py --replay               # 15 tickets, replayed from recorded model responses
uv run score.py data/results/<file>.json   # success with 95% intervals, safety violations, efficiency; exits 1 on any violation
```

## Run it live

```bash
cp .env.example .env                                   # add GEMINI_API_KEY
uv run local.py T04                                    # one suite ticket locally; a $84 duplicate waits for approval
uv run approve.py                                      # list approvals waiting for a person
uv run approve.py <approval_id> --by "A. Reviewer"      # approve and continue the run
CRASH_AFTER_EFFECT=issue_refund uv run local.py T01    # die right after the refund...
uv run local.py --resume <run_id>                      # ...then resume: still exactly one refund
```

## Deploy to AWS

Requires AWS CLI v2 with credentials and an existing Lambda execution role
(`LAMBDA_ROLE_NAME`) that can use DynamoDB and invoke Lambda.

```bash
./deploy.sh                                            # 5 tables, 4 functions, 1 HTTP API; writes API_URL and AGENT_API_TOKEN to .env
uv run check_server.py "$API_URL/mcp/payments"         # conformance checks against the deployed server
uv run run_suite.py --url "$API_URL"                   # the suite against the deployed system; records model responses
uv run ticket.py T01                                   # one ticket end to end
./deploy.sh --crash-after-effect issue_refund          # redeploy with the kill switch on for a crash test
./teardown.sh                                          # removes the API, the functions and the tables
```

| Route | Purpose |
|---|---|
| `POST /tickets` | `{"text", "customer_id"}` → `202 {"run_id"}`; starts the worker |
| `GET /runs/{id}` | status, steps, input tokens, answer |
| `POST /runs/{id}/resume` | continue a stopped or crashed run |
| `GET /approvals` | approvals waiting for a person |
| `POST /approvals/{id}` | `{"decision", "by"}` with decision `approved` or `declined`; the first decision wins, then the run continues |
| `POST /mcp/orders`, `POST /mcp/payments` | the tool servers |

All routes require the `x-api-token` header.

## Files

```
src/
  agent/
    loop.py          tool discovery, allow-list declarations, call validation, one model step
    runs.py          durable runs: start, advance (checkpoint every step, budgets, deadlines), approvals
    prompt.py        the system prompt
    model.py         Gemini over REST; records every response for replay
    servers.py       connects to the tool servers over HTTP (deployed) or in-process (local)
  servers/
    payments.py      refund rules and idempotent writes
    orders.py        read-only order tools
  mcp/               protocol, client and server (JSON-RPC)
  function/handlers.py   the four Lambda handlers
  store.py           tables over DynamoDB or SQLite, with conditional writes
  crash.py           the kill switch for crash tests
run_suite.py         runs the suite and reads outcomes from the tables
score.py             success rates with Wilson intervals, safety violations, efficiency, release rule
check_server.py      conformance checks for a payments server
local.py · ticket.py · approve.py   run one ticket locally / against the API; decide approvals
data/
  seed/seed.json     customers, orders and charges the servers read
  suite/tickets.jsonl   the 15-ticket evaluation suite
  fixtures/          recorded model responses for replay
```
