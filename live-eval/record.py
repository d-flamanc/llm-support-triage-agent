"""Send a dataset to the deployed API, one ticket at a time, tagging each call with its ticket ID.

The responses are also saved locally for troubleshooting. Scoring reads the DynamoDB
inference table instead (score.py --day), so it measures what the deployed service recorded.
"""
from __future__ import annotations

import argparse
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from harness import fixtures, golden


def triage_http(
    ticket: str, account: dict, policy_in: str, *, ticket_id: str | None = None
) -> dict:
    url = os.environ.get("TRIAGE_API_URL")
    token = os.environ.get("TRIAGE_API_TOKEN")
    if not url or not token:
        raise SystemExit("Set TRIAGE_API_URL and TRIAGE_API_TOKEN before running.")

    payload = {
        "ticket": ticket,
        "account": account,
        "policy_in": policy_in,
    }
    if ticket_id is not None:
        payload["ticket_id"] = ticket_id
    body = json.dumps(payload).encode("utf-8")

    request = Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "x-api-token": token,
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=35) as response:
            return json.load(response)
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise SystemExit(
            f"API returned HTTP {error.code}: {detail}"
        ) from error
    except (URLError, TimeoutError) as error:
        raise SystemExit(f"API connection failed: {error}") from error


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", default="live-single")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--policy-in", choices=["user", "system"], default="user")
    parser.add_argument("--dataset", default=str(golden.GOLDEN))
    args = parser.parse_args()

    if args.runs < 1:
        parser.error("--runs must be at least 1")

    items = golden.load_golden(args.dataset)
    accounts = golden.load_accounts()

    for run in range(1, args.runs + 1):
        path = fixtures.run_path(args.name, run)
        done = fixtures.recorded_ids(path)
        todo = [item for item in items if item["id"] not in done]
        print(
            f"{args.name} run {run}: {len(todo)} tickets remaining",
            flush=True,
        )

        for item in todo:
            record = triage_http(
                item["ticket"],
                accounts[item["account"]],
                args.policy_in,
                ticket_id=item["id"],
            )
            record.update({
                "id": item["id"],
                "run": run,
                "condition": args.name,
            })
            fixtures.append(path, record)
            print(
                f"{item['id']}: {record['action']} "
                f"amount={record.get('refund_amount')}",
                flush=True,
            )


if __name__ == "__main__":
    main()