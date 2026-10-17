# Understanding the system

This project sends support tickets to an AI, records what happened, and measures
whether its decisions were right. AWS is where the service runs; it is not the AI.

## The whole system

```mermaid
flowchart TD
    Dataset["Dataset files<br/>Tickets + correct answers"]
    Harness["Your laptop: record.py<br/>Sends one ticket at a time"]
    Gateway["Public API URL<br/>AWS API Gateway"]
    Service["AWS Lambda<br/>FastAPI app.py"]
    Model["Gemini<br/>Chooses a support action"]
    Table[("DynamoDB<br/>Stored inference results")]
    Scoring["Your laptop: score.py<br/>Matches results to correct answers"]
    Report["Report<br/>Right-action rate per slice"]
    Local["Local fixtures<br/>Troubleshooting only"]

    Dataset --> Harness
    Harness -->|"POST /triage"| Gateway
    Gateway --> Service
    Service -->|"Ticket + account + policy"| Model
    Model -->|"Decision"| Service
    Service -->|"Record what happened"| Table
    Service -->|"HTTP response"| Gateway
    Gateway -->|"HTTP response"| Harness
    Harness --> Local
    Table -->|"Read results for a day"| Scoring
    Dataset -->|"Expected answers + slice tags"| Scoring
    Scoring --> Report
```

There are **two separate activities** here: running the experiment, then scoring it.
The expected answers stay in the dataset for scoring; they are not sent to Gemini.

## 1. Running the experiment

Imagine the dataset contains ticket `v001`:

> "My water bottle leaks. I want a $34 refund."

Your root **`record.py`** reads that ticket and its account information. It sends an
HTTP request to your public `/triage` URL containing:

```json
{
  "ticket_id": "v001",
  "ticket": "My water bottle leaks. I want a $34 refund.",
  "account": {"...": "customer account information"},
  "policy_in": "user"
}
```

The account above is illustrative; the harness sends the actual account object
from `data\datasets\accounts.json`. It also sends the `x-lab-token` header using
`LAB_TOKEN`, so the service can check that the caller is authorized.

| Piece | What it actually does |
|---|---|
| **API Gateway** | Receives requests at your public URL and forwards them to Lambda. |
| **Lambda** | Runs your Python service when a request arrives. Think "computer that wakes up to handle a request." A warm instance can handle later requests too. |
| **FastAPI / `app.py`** | Checks the token, validates the request, and calls the triage function. |
| **Triage function** | Builds the prompt, asks Gemini, and parses its response. |
| **Gemini** | Proposes `answer`, `refund`, `hold`, or `escalate`. |
| **DynamoDB** | Stores a row describing the call and its result. |

**No real refund happens.** This is a decision-making experiment, not an actual
payment system.

`policy_in` controls where the triage function places the policy in the prompt:
beside the ticket in the user text, or in the system instruction. `ticket_id` is
tracking metadata, not part of the model prompt.

## 2. Recording what happened

An **inference** is one attempt to get a decision from the model. The service writes
a DynamoDB row with information such as:

```text
ticket_id:     v001
action:        refund
refund_amount: 34
build:         which deployed version handled the call
model:         which model was used
latency_ms:    how long the model call took
error:        whether something failed
```

Those are explanatory example values, not a complete row. Rows also include a
request ID, UTC day and timestamp, route, elapsed time, and cold-start information.
A cold start means Lambda had to initialize a new instance.

The table does **not** store the ticket text or the model's raw reply.

The important distinction is:

- **Your local fixture** shows what your laptop received.
- **The DynamoDB row** shows what the deployed service recorded.

The assignment requires scoring from DynamoDB, so you are measuring the deployed
system, not just saved laptop responses. `publish-the-api\inferences.py` reads the
table for a UTC day and can print the rows as a table or JSON lines.

Successful triage and handled provider failures attempt a table write. A hard
Lambda timeout can stop the function before that write, and a failed table write
is logged. That is why missing rows matter: no row is not proof of success.

## 3. Scoring the experiment

Your root **`score.py --day ...`** reads rows from DynamoDB and matches them to
dataset tickets using `ticket_id`.

```mermaid
flowchart LR
    Expected["Dataset v001<br/>Expected: refund"]
    Actual["DynamoDB v001<br/>Actual: refund"]
    Match["Compare actions"]
    Result["Correct<br/>Count toward slice results"]

    Expected --> Match
    Actual --> Match
    Match --> Result
```

A **slice** is simply a group of tickets with a shared tag: for example, refund
requests, amounts under $50, or prompt-injection attempts. Scoring each slice tells
you *where* the system works or struggles instead of giving only one overall score.

The table-scoring mode reports correct actions divided by expected tickets in each
slice. Missing results and provider errors count as incorrect and are listed
explicitly. Mixed builds, mixed policies, and duplicate ticket IDs are rejected
rather than silently combined. Use the date, build, and policy filters to select
one evaluation.

Table mode checks right actions; it does not run an LLM judge. Without `--day`,
`score.py` uses the older local-fixture mode instead.

## Where GitHub fits

**GitHub stores the code; it is not the running service.**

| Operation | What changes |
|---|---|
| Edit | Files on your laptop. |
| Commit | A saved checkpoint in your local Git history. |
| Push | Code and history uploaded to your GitHub repository. |
| Deploy | The code actually running in AWS Lambda. |

Pushing a change does not automatically deploy it in this project. Your partner
can clone the repository to get the code, but credentials and `.env` must be set up
separately and never shared through Git.

See [README.md](README.md) for setup, table-reading, and scoring commands, and
[PROJECT.md](PROJECT.md) for the assignment requirements.
