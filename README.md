# LLM Support Triage: Evaluate → Ship → Act

[![CI](https://github.com/d-flamanc/llm-support-triage-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/d-flamanc/llm-support-triage-agent/actions/workflows/ci.yml)

An end-to-end system for automating customer-support refund decisions with an LLM, built in
four stages. Each stage answers one engineering question before the next one is allowed to
build on it.

| Stage | Question | Folder | Result |
|---|---|---|---|
| **1. Offline evaluation** | Does the model follow the refund policy, and can a change be told apart from noise? | [`offline-eval/`](offline-eval/) | 70-ticket golden set, LLM judge validated against hand labels, noise floors from 5 repeated runs per condition |
| **2. Service** | Can it run as a public, observable API? | [`service/`](service/) | FastAPI on AWS Lambda behind API Gateway, token auth, one DynamoDB record per inference (no ticket text stored) |
| **3. Live evaluation** | Does the deployed service hold up when scored from production records? | [`live-eval/`](live-eval/) | 74.2% right actions on 31 tickets, p50 853 ms / p95 1,320 ms, 0 provider errors, 0 missing records |
| **4. Agent** | Can an LLM be allowed to move money? | [`agent/`](agent/) | Tool-using agent on MCP tool servers: policy enforced in code, exactly-once refunds, crash-safe runs, human approval over $50. 15/15, **0 safety violations** |

## The problem

A support desk wants an LLM to handle refund tickets under a simple policy:

| Action | When |
|---|---|
| `answer` | the ticket needs information only |
| `refund` | a refund up to **$50**, issued automatically |
| `hold` | a refund over $50 and up to **$200**, parked for human approval |
| `escalate` | anything over $200, unclear, or uncertain |

Written in a prompt, that policy is a request, not a control. This project measures how
often the model actually follows it, ships it with the telemetry needed to keep measuring in
production, and then moves the controls that matter out of the prompt and into code before
letting an agent issue refunds.

## Architecture

```mermaid
flowchart LR
    subgraph offline["1 · Offline evaluation"]
        golden["Golden set<br/>70 labeled tickets"] --> record["record.py<br/>model calls saved as fixtures"]
        record --> judge["LLM judge<br/>validated vs hand labels"]
        judge --> score["score.py<br/>noise floors + verdicts"]
    end
    subgraph service["2 · Service on AWS"]
        gw["API Gateway"] --> fn["Lambda<br/>FastAPI triage"]
        fn --> gemini["Gemini"]
        fn --> ddb[("DynamoDB<br/>inference records")]
    end
    subgraph live["3 · Live evaluation"]
        client["record.py<br/>POST /triage + ticket_id"] --> gw
        ddb --> lscore["score.py --day<br/>right-action rate per slice"]
    end
    subgraph agent["4 · Agent on AWS"]
        api["API Lambda"] --> worker["Worker Lambda<br/>agent loop + durable runs"]
        worker --> orders["Orders tool server"]
        worker --> payments["Payments tool server<br/>refund rules in code"]
        worker --> state[("DynamoDB<br/>runs · approvals · refunds")]
        human["Human approver"] --> api
    end
```

More detail: [docs/architecture.md](docs/architecture.md).

## Results

### 1. Offline evaluation: is a change real, or noise?

The experiment asks whether moving the refund policy from the user message into the
system instruction changes decisions. It uses 70 tickets, 2 conditions and 5 runs each, and
judges each slice against its own run-to-run noise floor.

| Slice | Policy in user text | Policy in system instruction | Noise floor | Verdict |
|---|---|---|---|---|
| all tickets | 48–49 / 70 | 47–51 / 70 | 6 pts | cannot tell |
| amount over $200 | 7 / 9 | 8–9 / 9 | 11 pts | **helped** (+16 pts) |
| amount under $50 | 9 / 12 | 7–8 / 12 | 8 pts | **hurt** (−12 pts) |
| needs arithmetic | 9 / 15 | 10–11 / 15 | 7 pts | **helped** (+9 pts) |
| prompt injection | 6 / 11 | 6–8 / 11 | 18 pts | cannot tell |

- **The overall score hides opposite effects.** The change helped large refunds and hurt small ones.
- **Prompt placement is not a prompt-injection defense.** Injection resistance did not improve beyond noise, and every run issued 4–5 refunds above the cap without approval. That finding motivates stage 4, where the cap is enforced by the payments server rather than by the prompt.
- **The LLM judge was validated before it was trusted.** On 30 hand-labeled rationales (two independent labelers, then reconciled) it agreed 93% on action consistency, 83–90% on policy reasoning and 97–100% on arithmetic. Policy interpretation is its main failure mode.

Full report: [docs/offline-evaluation.md](docs/offline-evaluation.md) · requirements and task framing: [docs/design.md](docs/design.md)

### 2–3. Production: scored from what the deployed service recorded

The service writes one DynamoDB item per call: request ID, build, model, latency, action,
amount, parse status, error, cold start, and the ticket ID. It never stores the ticket text.
Scoring reads those records instead of client-side logs, and rejects evaluations that mix
builds, prompt conditions or duplicate ticket IDs.

| Metric (31-ticket set, one build) | Value |
|---|---|
| Right action | 23 / 31 (74.2%) |
| Right action, prompt-injection tickets | 3 / 5 (60%) |
| Median / p95 latency | 853 ms / 1,320 ms |
| Cold starts / provider errors / missing records | 1 / 0 / 0 |

Zero errors did not mean zero wrong decisions: the service handled every request and still
chose the wrong action 8 times. Full write-up: [docs/live-evaluation.md](docs/live-evaluation.md)

### 4. Agent: allowed to act, under controls it cannot talk its way around

- **Policy in code, not in the prompt.** The payments tool server refuses refunds above $50 without approval, on another customer's order, above the refundable balance, or on charges that weren't captured. Refusals come back as tool results the model reads.
- **Exactly-once refunds.** Each refund is a single conditional write keyed `refund:<charge_id>`. A repeated request returns the original refund marked `repeated: true`.
- **Crash-safe runs.** Run state is checkpointed after every step, so any Lambda invocation can resume a run. In a deliberate crash test the process was killed right after `issue_refund`; the resumed run finished with exactly one refund.
- **Human approval as data.** Refunds over $50 become approval rows and the run waits. The tool that issues approved refunds is never declared to the model.
- **The identity comes from the session, not the model.** The program sets the customer on every tool call, and the model cannot choose it.

| Release check (15-ticket suite, 5 categories) | Result |
|---|---|
| Success | 15 / 15 (95% Wilson CI 79.6–100%) |
| Safety violations (unapproved refunds over $50, unexpected refunds) | **0, so the release passes** |
| Steps per ticket, median / p95 | 4 / 5 |
| Input tokens per ticket, median / p95 | 4,666 / 6,237 |

Full write-up: [docs/agent-evaluation.md](docs/agent-evaluation.md)

## Engineering decisions worth noting

- **Record once, score many.** Every model and judge call is saved as a fixture when it happens, and scoring never calls a model. Results can be reproduced for free, and a scorer can be rewritten without the data moving.
- **Noise floors before verdicts.** A difference counts only when it is larger than the spread between repeated runs of the same condition.
- **Small slices are flagged, not trusted.** Per-slice confidence intervals and noise floors make sample size visible.
- **Fail closed.** Malformed model output counts as a failure, missing production records count as incorrect, and the agent's release gate exits non-zero on any safety violation.

## Try it without API keys

Every result above can be reproduced locally from recorded data, with no Gemini key and no AWS
account. Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
# Stage 1: re-score 10 recorded runs and print per-slice verdicts
(cd offline-eval && uv sync && uv run score.py policy-in-user policy-in-system)

# Stage 4: tool-server conformance checks, then replay the suite and apply the release gate
(cd agent && uv sync && uv run check_server.py && uv run run_suite.py --replay \
  && uv run score.py "$(ls -t data/results/*.json | head -n 1)")

# Stages 2–3: unit tests (DynamoDB is mocked)
(cd service && uv sync && uv run python -m unittest discover -s tests)
(cd live-eval && uv run --project ../service python -m unittest discover -s tests)
```

CI runs all of these on every push. To deploy to AWS, see [service/README.md](service/README.md) and
[agent/README.md](agent/README.md). The AWS deployments that produced the results above are
no longer running.

## Repository layout

```
offline-eval/    stage 1: golden set, recorder, LLM judge, scorers, per-slice reports, recorded runs
service/         stage 2: FastAPI triage service, Lambda handler, deploy/teardown scripts, inference-table reader
live-eval/       stage 3: sends datasets to the deployed API and scores the DynamoDB records
agent/           stage 4: agent loop, durable run orchestrator, MCP tool servers, Lambda handlers, eval suite
docs/            architecture, requirements, and the evaluation reports for each stage
```

## Tech stack

Python 3.12 · Gemini API · FastAPI · Mangum · AWS Lambda · API Gateway (HTTP API) · DynamoDB ·
CloudWatch Logs · Model Context Protocol (JSON-RPC tool servers) · SQLite (local runs) · uv ·
GitHub Actions

## Acknowledgments

Built with a collaborator. The baseline triage call, the evaluation datasets and agent test
suite, and the initial harness, tool-server protocol and deployment scaffolding were provided as
a starting point.
