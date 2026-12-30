# Stage 3: live evaluation

Measures the deployed service, not a local copy. [`record.py`](record.py) sends a dataset to the
public `/triage` endpoint, tagging each request with its `ticket_id`.
[`score.py --day`](score.py) then reads that day's records from the DynamoDB inference table and
scores them against the dataset's expected actions, per slice.

Results: [../docs/live-evaluation.md](../docs/live-evaluation.md)

## Run it

Uses the service's environment (boto3 for DynamoDB). Requires a deployed service
([../service/README.md](../service/README.md)) and AWS credentials that can query the table.

```bash
export TRIAGE_API_URL=https://<api-id>.execute-api.us-east-1.amazonaws.com/triage   # written to service/.env by deploy.sh
export TRIAGE_API_TOKEN=<token>                                                     # likewise

uv run --project ../service record.py --dataset data/datasets/large.json --name live-large
uv run --project ../service score.py --day 2026-10-17 --dataset data/datasets/large.json
uv run --project ../service score.py --day 2026-10-17 --build 2026-10-17.1740 --policy-in user --dataset data/datasets/large.json
```

## Scoring rules

- Rows are matched to tickets by `ticket_id`. Rows without one are counted and ignored.
- Missing tickets and provider errors count as incorrect, and are listed by ID.
- An evaluation that mixes builds or `policy_in` values, or contains duplicate ticket IDs, is rejected. Use `--build` and `--policy-in` to select one evaluation.
- Without `--day`, `score.py` scores local recordings in `fixtures/` instead (troubleshooting only).

## Tests

```bash
uv run --project ../service python -m unittest discover -s tests
```

The tests simulate DynamoDB rows and pagination, so they need no AWS access.
