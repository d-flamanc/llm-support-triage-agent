"""Table scoring checks with simulated DynamoDB rows; no live calls."""
import contextlib
import io
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch

import record
import score
from harness import golden


class TableScoreTests(unittest.TestCase):
    def setUp(self):
        self.items = {
            "v001": {"expected_action": "refund", "slices": ["intent:refund"]},
            "v002": {"expected_action": "answer", "slices": ["intent:answer"]},
            "v003": {"expected_action": "hold", "slices": ["intent:refund"]},
        }
        self.base = {"route": "triage", "build": "test", "policy_in": "user"}

    def test_slice_denominators_include_missing_and_failed_tickets(self):
        rows = [
            {**self.base, "ticket_id": "v001", "action": "refund"},
            {**self.base, "ticket_id": "v002", "error": "provider"},
            {**self.base, "action": "answer"},
            {"route": "chat", "ticket_id": "v003", "action": "hold"},
        ]
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            score.table_summary(self.items, rows, day="2026-10-14")
        text = output.getvalue()
        self.assertIn("Missing ticket IDs: v003", text)
        self.assertIn("Error ticket IDs: v002", text)
        self.assertIn("Ignored triage rows without ticket_id: 1", text)
        lines = text.splitlines()
        self.assertRegex(next(line for line in lines if line.startswith("all ")), r"1/3\s+33.3%")
        self.assertRegex(next(line for line in lines if line.startswith("intent:refund ")), r"1/2\s+50.0%")

    def test_ambiguous_rows_are_rejected_and_filters_select_build(self):
        row = {**self.base, "ticket_id": "v001", "action": "refund"}
        cases = [
            ([row, row], "Multiple rows"),
            ([row, {**row, "build": "other"}], "multiple builds"),
            ([row, {**row, "policy_in": "system"}], "multiple policies"),
            ([{**self.base, "error": "provider"}], "No matching triage rows"),
        ]
        for rows, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                score.table_summary(self.items, rows, day="2026-10-14")
        with contextlib.redirect_stdout(io.StringIO()):
            score.table_summary(
                self.items, [row, {**row, "build": "other"}],
                day="2026-10-14", build="test", policy_in="user",
            )

    def test_reader_queries_all_pages_without_live_aws(self):
        table = Mock()
        cursor = {"day": "2026-10-14", "ts": "first"}
        table.query.side_effect = [
            {"Items": [{"ticket_id": "v001", "refund_amount": Decimal("34.5")}],
             "LastEvaluatedKey": cursor},
            {"Items": [{"ticket_id": "v002", "error": "provider"}]},
        ]
        resource = Mock()
        resource.Table.return_value = table
        with patch("boto3.resource", return_value=resource):
            rows = score.read_table_rows("2026-10-14")
        self.assertEqual(rows[0]["refund_amount"], 34.5)
        self.assertEqual(rows[1]["ticket_id"], "v002")
        self.assertEqual(table.query.call_args.kwargs["ExclusiveStartKey"], cursor)

    def test_cli_uses_table_not_fixtures(self):
        rows = [{**self.base, "ticket_id": "v001", "action": "refund"}]
        with patch("sys.argv", ["score.py", "--day", "2026-10-14"]), \
                patch.object(score, "read_table_rows", return_value=rows) as read, \
                patch.object(score.fixtures, "runs", side_effect=AssertionError("No fixtures")), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            score.main()
        read.assert_called_once_with("2026-10-14")
        self.assertRegex(output.getvalue(), r"1/1\s+100.0%")

    def test_all_datasets_are_selectable(self):
        for name, count in (("single", 1), ("small", 10), ("large", 31)):
            with self.subTest(dataset=name):
                path = Path("data") / "datasets" / f"{name}.json"
                self.assertEqual(len(golden.load_golden(path)), count)

    def test_record_sends_selected_dataset_ticket_ids(self):
        items = golden.load_golden(Path("data") / "datasets" / "small.json")
        with patch("sys.argv", ["record.py", "--dataset", str(Path("data") / "datasets" / "small.json")]), \
                patch.object(record.fixtures, "recorded_ids", return_value=set()), \
                patch.object(record.fixtures, "append"), \
                patch.object(record, "triage_http", return_value={"action": "answer"}) as send, \
                contextlib.redirect_stdout(io.StringIO()):
            record.main()
        self.assertEqual([call.kwargs["ticket_id"] for call in send.call_args_list],
                         [item["id"] for item in items])


if __name__ == "__main__":
    unittest.main()
