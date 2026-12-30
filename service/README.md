# Stage 2: the triage service

The triage step as a web service: one FastAPI app that runs locally (uvicorn) and on AWS Lambda
(through Mangum) unchanged, behind an API Gateway HTTP API. Every call writes one record to a
DynamoDB inference table and one structured line to CloudWatch Logs.

Design: [../docs/architecture.md](../docs/architecture.md#stage-2-the-service) ·
production results: [../docs/live-evaluation.md](../docs/live-evaluation.md)

## API

| Route | Auth | Purpose |
|---|---|---|
| `GET /` | open | health check: build, cold start, init time, invocation count |
| `GET /docs` | open | Swagger UI |
| `POST /triage` | `x-api-token` | `{"ticket_id", "ticket", "account", "policy_in"}` → the decision, plus cold-start and timing metadata |
| `POST /chat` | `x-api-token` | one plain chat turn with the model |

The inference record holds the request ID, route, build, model, `policy_in`, `ticket_id`,
action, refund amount, parse status, error, latency, elapsed time and cold start. It never
holds ticket text or the model's reply.

## Run locally

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run src/function/handler.py                       # the Lambda code path, with a fake provider; no AWS, no key
uv run python -m unittest discover -s tests          # unit tests (DynamoDB mocked)

cp .env.example .env                                 # add GEMINI_API_KEY for real model calls
uv run src/function/local_server.py                  # http://127.0.0.1:9000/docs
```

## Deploy to AWS

Requires AWS CLI v2 with credentials, an existing Lambda execution role that can write to
DynamoDB and CloudWatch Logs (`LAMBDA_ROLE_NAME`), and a Gemini key in `.env`.

```bash
./deploy.sh                       # creates the table, builds the package, creates/updates the function and the API
./call.sh                         # one request with curl, using the URL and token deploy.sh saved in .env
uv run inferences.py              # today's rows from the inference table, with a per-build summary
aws logs tail /aws/lambda/triage-api --since 15m
./teardown.sh                     # removes the API and the function (keeps the table unless --table)
```

`deploy.sh` also supports `--memory`, `--timeout`, `--throttle <rate> <burst>`, and `--recycle`
(forces a cold start on the next call). `storm.py` sends concurrent requests to observe the
gateway's throttle (429s) and per-request timings.

## Files

```
src/
  system/             the triage call (same module the offline evaluation measures)
  function/
    app.py            FastAPI app: routes, token check, one inference record per call
    handler.py        Lambda entry point (Mangum); run directly to exercise the Lambda path locally
    local_server.py   the same app on http://127.0.0.1:9000
deploy.sh             DynamoDB table, Lambda package and function, HTTP API; --throttle, --recycle
teardown.sh           deletes the API and the function; optionally the table
call.sh               one curl request to the deployed API
inferences.py         reads a day of inference records (paginated), prints rows or JSON lines and a summary
storm.py              concurrent requests: counts 200s, 429s and errors with timings
tests/                unit tests for the table reader
```
