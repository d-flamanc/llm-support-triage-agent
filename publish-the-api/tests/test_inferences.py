"""Offline checks for the DynamoDB reader; no AWS or model calls."""
import contextlib
import io
import json
import unittest
from decimal import Decimal
from unittest.mock import Mock, patch

import inferences


class InferenceReaderTests(unittest.TestCase):
    def test_day_rows_reads_all_pages_and_converts_numbers(self):
        table = Mock()
        cursor = {"day": "2026-10-14", "ts": "10:00:00#first"}
        table.query.side_effect = [
            {
                "Items": [{"ticket_id": "v001", "latency_ms": Decimal("12")}],
                "LastEvaluatedKey": cursor,
            },
            {"Items": [{"ticket_id": "v002", "refund_amount": Decimal("34.50")}]},
        ]

        rows = inferences.day_rows(table, "2026-10-14")

        self.assertEqual(rows, [
            {"ticket_id": "v001", "latency_ms": 12},
            {"ticket_id": "v002", "refund_amount": 34.5},
        ])
        self.assertEqual(table.query.call_count, 2)
        self.assertNotIn("ExclusiveStartKey", table.query.call_args_list[0].kwargs)
        self.assertEqual(table.query.call_args_list[1].kwargs["ExclusiveStartKey"], cursor)
        condition = table.query.call_args_list[0].kwargs["KeyConditionExpression"]
        self.assertEqual(condition.get_expression()["values"][1], "2026-10-14")
        json.dumps(rows)

    def test_empty_day(self):
        table = Mock()
        table.query.return_value = {"Items": []}
        self.assertEqual(inferences.day_rows(table, "2026-10-14"), [])
        table.query.assert_called_once()

    def run_reader(self, rows, *options):
        table = Mock()
        table.query.return_value = {"Items": rows}
        resource = Mock()
        resource.Table.return_value = table
        output = io.StringIO()
        with patch("sys.argv", ["inferences.py", "--day", "2026-10-14", *options]), \
                patch.object(inferences.boto3, "resource", return_value=resource), \
                contextlib.redirect_stdout(output):
            inferences.main()
        resource.Table.assert_called_once_with(inferences.TABLE)
        return output.getvalue()

    def test_prints_ticket_id_and_handles_older_rows(self):
        output = self.run_reader([
            {"ts": "10:00:00#one", "route": "triage", "ticket_id": "v001",
             "action": "refund", "refund_amount": Decimal("34")},
            {"ts": "10:00:01#two", "route": "chat", "error": "ServerError"},
        ])
        self.assertIn("2 inferences", output)
        self.assertIn("ticket_id", output)
        self.assertIn("v001", output)
        self.assertIn("ServerError", output)

    def test_json_preserves_matching_and_error_fields(self):
        rows = [
            {"ticket_id": "v001", "request_id": "one", "route": "triage",
             "build": "test", "action": "refund", "refund_amount": Decimal("34.5")},
            {"ticket_id": "v002", "request_id": "two", "route": "triage",
             "build": "test", "error": "provider"},
        ]
        output = self.run_reader(rows, "--json")
        decoded = [json.loads(line) for line in output.splitlines()]
        self.assertEqual(decoded, [
            {**rows[0], "refund_amount": 34.5},
            rows[1],
        ])


if __name__ == "__main__":
    unittest.main()
