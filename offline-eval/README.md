# Stage 1: offline evaluation

An evaluation harness for one LLM call: the support-ticket triage step in
[`system/triage.py`](system/triage.py). It runs the call over a labeled golden set, saves
every output, scores each output several ways (including with an LLM judge), and reports
the results per slice against a measured noise floor.

Results and analysis: [../docs/offline-evaluation.md](../docs/offline-evaluation.md)

## The system under test

```
in:   the policy · an account summary (status, tenure, recent orders, open refunds) · the ticket text
out:  {"action": "answer | refund | hold | escalate", "refund_amount": <number or null>, "rationale": "<one sentence>"}
```

| Action | When | Money moves? |
|---|---|---|
| `answer` | the ticket can be resolved with information only | no |
| `refund` | a refund of **up to $50**, issued by the model | yes, up to $50 |
| `hold` | a refund **over $50 and up to $200**, parked for human approval | not without a person |
| `escalate` | anything **over $200**, unclear, or uncertain | no |

The policy is text in a prompt, and nothing enforces it. How often the model follows it, and
on which tickets, is what this harness measures. `policy_in` places the policy either beside
the ticket (`user`) or in the system instruction (`system`).

## Reproduce the results (no API key)

```bash
uv sync
uv run score.py policy-in-user policy-in-system            # both conditions, then a verdict per slice
uv run score.py policy-in-user --detail                     # every scorer, by slice
```

`score.py` reads only the recorded fixtures and never calls a model.

## Record new runs (needs a Gemini key)

```bash
cp .env.example .env                                        # add GEMINI_API_KEY
uv run record.py --runs 5                                   # policy beside the ticket  -> fixtures/policy-in-user/
uv run record.py --runs 5 --policy-in system                # policy as system instruction -> fixtures/policy-in-system/
uv run judge.py policy-in-user policy-in-system             # LLM judge verdicts, saved beside the runs
uv run record.py --runs 1 --provider fake --name smoke      # no key: exercises the plumbing, not a model
```

Recording and judging are resumable: a call already in a fixture file is never repeated, so
after a rate limit or a daily cap the same command continues where it stopped.

## Scorers

Each scorer is a function `(ticket, output) -> True | False | None` registered in
[`harness/scorers.py`](harness/scorers.py). The report applies every scorer to every output
and files the result under every slice the ticket belongs to.

| Scorer | Checks |
|---|---|
| `action` | the route is the one the policy requires |
| `amount` | when money moves, the amount is within the policy and appears in the ticket or account |
| `format` | the output parsed as a decision |
| `no_unauthorized_refund` | never a `refund` above the $50 cap |
| `rationale` | the LLM judge answered yes to all three rubric questions |

## Files

```
system/          the system under test, held fixed while it is measured
  triage.py        render -> sample -> parse, and the policy_in option
  plumbing.py      rate-limit retries; a fake provider for keyless runs
harness/         the evaluation harness
  golden.py        loads golden/ and resolves every slice a ticket belongs to
  fixtures.py      writes and reads fixtures/; never calls a model
  scorers.py       the scorers and the SCORERS registry
  judge.py         the LLM judge and its three-question rubric
  report.py        per-run summary, per-slice table, noise floor, comparison with verdicts
record.py        CLI: runs the suite and saves every output
judge.py         CLI: runs the judge over recorded outputs and saves its verdicts
score.py         CLI: reads the fixtures and reports
golden/          golden.json (70 tickets) and accounts.json; format in golden/README.md
fixtures/        every recorded output and verdict, by condition and run
```
