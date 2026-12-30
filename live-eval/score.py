"""Score: read DynamoDB or local troubleshooting fixtures, never the model.

    python score.py --day 2026-10-14 --dataset data/datasets/single.json
    python score.py --day 2026-10-14 --build 2026-10-14.1347 --policy-in user
    uv run score.py policy-in-user             # one condition: right action per run, noise floor, by slice
    uv run score.py policy-in-user policy-in-system      # two conditions: the same, then a verdict per slice
    uv run score.py policy-in-user --detail    # every scorer by slice

Table mode reports right actions per dataset slice. Local-fixture mode uses
harness/scorers.py and harness/report.py.
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
from pathlib import Path

from harness import fixtures, golden


def read_table_rows(day: str) -> list[dict]:
    """Reuse the service's table reader, including its pagination and Decimal conversion."""
    path = Path(__file__).resolve().parents[1] / "service" / "inferences.py"
    spec = importlib.util.spec_from_file_location("inference_reader", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load the table reader at {path}")
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    table = reader.boto3.resource("dynamodb", region_name="us-east-1").Table(reader.TABLE)
    return reader.day_rows(table, day)


def table_summary(
    items: dict[str, dict], rows: list[dict], *, day: str,
    build: str | None = None, policy_in: str | None = None,
) -> None:
    selected = [
        row for row in rows
        if row.get("route") == "triage"
        and (build is None or row.get("build") == build)
        and (policy_in is None or row.get("policy_in") == policy_in)
    ]
    unidentified = sum(not row.get("ticket_id") for row in selected)
    matched = [row for row in selected if row.get("ticket_id") in items]
    if not matched:
        raise ValueError(
            f"No matching triage rows for {day}; {unidentified} rows lack ticket_id. "
            "Check the date and filters; older deployments did not record ticket_id."
        )
    if len({row.get("build") for row in matched}) > 1:
        raise ValueError("Matching rows span multiple builds; select one with --build.")
    if len({row.get("policy_in") for row in matched}) > 1:
        raise ValueError("Matching rows span multiple policies; select one with --policy-in.")
    records: dict[str, dict] = {}
    for row in matched:
        ticket_id = row["ticket_id"]
        if ticket_id in records:
            raise ValueError(
                f"Multiple rows match ticket {ticket_id}; narrow --day, --build or "
                "--policy-in to one evaluation. Duplicate rows are not scored."
            )
        records[ticket_id] = row

    missing = sorted(set(items) - set(records))
    errors = sorted(ticket_id for ticket_id, row in records.items() if row.get("error"))
    print(f"DYNAMODB RIGHT ACTION: {day} | build={matched[0].get('build')} "
          f"| policy_in={matched[0].get('policy_in')}")
    print(f"Matched {len(records)}/{len(items)} tickets; provider errors: {len(errors)}")
    print(f"Missing ticket IDs: {', '.join(missing) or 'none'}")
    print(f"Error ticket IDs: {', '.join(errors) or 'none'}")
    print(f"Ignored triage rows without ticket_id: {unidentified}")
    print("Missing rows and error rows count as incorrect; this may be an incomplete evaluation.")
    print(f"\n{'slice':30s} {'right/expected':>14s} {'rate':>8s} {'missing':>8s} {'errors':>8s}")
    for tag in sorted({tag for item in items.values() for tag in golden.tags(item)}):
        ids = [ticket_id for ticket_id, item in items.items() if tag in golden.tags(item)]
        right = sum(
            ticket_id in records
            and not records[ticket_id].get("error")
            and records[ticket_id].get("action") == items[ticket_id]["expected_action"]
            for ticket_id in ids
        )
        absent = sum(ticket_id not in records for ticket_id in ids)
        failed = sum(bool(records.get(ticket_id, {}).get("error")) for ticket_id in ids)
        print(f"{tag:30s} {str(right) + '/' + str(len(ids)):>14s} "
              f"{100 * right / len(ids):>7.1f}% {absent:>8d} {failed:>8d}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("conditions", nargs="*")
    p.add_argument("--detail", action="store_true", help="every scorer, by slice")
    p.add_argument("--dataset", default=str(golden.GOLDEN))
    p.add_argument("--day", help="read DynamoDB results for this UTC date (YYYY-MM-DD)")
    p.add_argument("--build", help="select one deployment build in table mode")
    p.add_argument("--policy-in", choices=["user", "system"], help="select a policy in table mode")
    args = p.parse_args()

    items = {i["id"]: i for i in golden.load_golden(args.dataset)}
    if args.day:
        if args.conditions or args.detail:
            p.error("--day cannot be combined with fixture conditions or --detail")
        try:
            if dt.date.fromisoformat(args.day).isoformat() != args.day:
                raise ValueError("Use YYYY-MM-DD for --day")
        except ValueError:
            p.error("Use a valid YYYY-MM-DD date for --day")
        rows = read_table_rows(args.day)
        try:
            table_summary(items, rows, day=args.day, build=args.build, policy_in=args.policy_in)
        except ValueError as error:
            p.error(str(error))
        return
    if args.build or args.policy_in:
        p.error("--build and --policy-in require --day")

    from harness import report

    tables_by: dict[str, list] = {}
    for condition in args.conditions or ["policy-in-user"]:
        runs = [(name, [r for r in records if r["id"] in items]) for name, records in fixtures.runs(condition)]
        if not runs:
            print(f"no fixtures under {fixtures.FIXTURES / condition}; run record.py first")
            continue
        tables_by[condition] = [report.per_slice(items, records) for _, records in runs]
        report.summary(condition, runs, tables_by[condition], items, detail=args.detail)
    if len(tables_by) == 2:
        (a, ta), (b, tb) = tables_by.items()
        report.compare(a, ta, b, tb, items)


if __name__ == "__main__":
    main()
