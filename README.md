# Ship it

Project 2 of AI Systems Engineering: the triage service behind a public API, every
inference in a DynamoDB table, and your evaluation harness run against the live service.

| | |
|---|---|
| **The assignment** | [PROJECT.md](PROJECT.md) |
| **How the system works** | [SYSTEM_DESIGN.md](SYSTEM_DESIGN.md): diagrams and beginner-friendly notes |
| **The datasets** | [data/datasets/README.md](data/datasets/README.md): one ticket, ten, and thirty-one |

## Partner setup

This P2 repository includes the lab service as a regular `publish-the-api` folder;
no separate clone of that lab is required. The original P1 project is unchanged.
From a clean clone, install Python 3.12 or newer and `uv`, then run in PowerShell:

```powershell
Set-Location publish-the-api
uv sync --locked
Copy-Item .env.example .env
Set-Location ..
```

Fill in your own local `.env` values as described in `publish-the-api\README.md`.
Never commit `.env` or real AWS credentials. The ignored
`publish-the-api\.git-local-backup` is only a local backup of the lab's Git history;
your partner does not need it.

Table queries use your current AWS credentials, not the placeholder text file in
`aws`. The root HTTP harness reads `LAB_URL` and `LAB_TOKEN` from its process
environment; it does not load `.env` automatically. Set them in your PowerShell
session before an authorized live run. `LAB_URL` must include `/triage`.

The service code is in `publish-the-api`; the copied P1 harness is in `harness`.
The root `record.py` sends `data\datasets\single.json` to the URL in `LAB_URL`
(the full `/triage` endpoint), using `LAB_TOKEN` for authentication.

Each request includes the dataset's `id` as `ticket_id`. The service accepts this
optional field and records it in DynamoDB on successful triage and handled provider
failures, so table rows can later be matched to dataset tickets. Older callers can
still omit it. This requires deploying the updated service; the current deployment
does not yet have this wiring.

Local `fixtures` recordings are for troubleshooting, not the required table-based
scoring. Live calls are paused until Gemini recovers; redeployment and table-based
scoring remain future steps.

## Read a day's DynamoDB results

The reader is `publish-the-api\inferences.py`. From the `ship-it` folder in
PowerShell, using the lab's existing Python environment:

```powershell
.\publish-the-api\.venv\Scripts\python.exe .\publish-the-api\inferences.py --day 2026-10-14
```

This queries `triage-inferences` in `us-east-1` using your current AWS credentials.
Set `$env:INFERENCES_TABLE` if your table has a different name. Dates are UTC;
omit `--day` for today, or use `--days 2` to include yesterday.
The reader follows all query pages and prints rows plus a summary.
The `ticket_id` column matches triage results to dataset IDs such as `v001`.
Older rows and `/chat` calls can have a blank ID.

For JSON lines that preserve every table field for later scoring:

```powershell
.\publish-the-api\.venv\Scripts\python.exe .\publish-the-api\inferences.py --day 2026-10-14 --json
```

Reading the table does not call Gemini or redeploy the service. These commands
require valid AWS credentials with permission to query the table. Table-based
scoring can now read the table directly with `score.py --day`.

## Score table results by slice

From the `ship-it` folder, use the same Python environment:

```powershell
.\publish-the-api\.venv\Scripts\python.exe .\score.py --day 2026-10-14 --dataset .\data\datasets\single.json
```

Replace the dataset with `small.json` or `large.json` when those evaluations have
been run. This command queries DynamoDB, matches triage rows by `ticket_id`, and
prints right actions / expected tickets and the percentage for every slice.
It does not read laptop fixtures or call a model.

Use `--build <build-identifier>` and `--policy-in user` (or `system`) to select
one evaluation when needed. Mixed builds, mixed policies, and duplicate ticket
IDs are rejected rather than silently pooled or overwritten. Missing tickets
and provider errors are shown and count as incorrect; missing tickets mean the
evaluation is incomplete. Rows without `ticket_id` cannot be matched.

The harness also accepts `record.py --dataset .\data\datasets\small.json --name live-small`
(and likewise `large.json` with a different `--name`). Do not run it while live
calls are paused. The deployed service still needs the ticket-ID update before
new live evaluations can be scored this way. Without `--day`, `score.py` retains
its original local-fixture mode.
