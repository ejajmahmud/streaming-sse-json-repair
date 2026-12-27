"""Unit tests for streaming-sse-json-repair."""
import io
import json
import unittest
from contextlib import redirect_stdout

from streaming_sse_json_repair import (
    JsonRepairError,
    StreamJsonRepairer,
    extract_sse_content,
    repair_json,
)
from streaming_sse_json_repair.cli import main as cli_main


class TestStreamingSseJsonRepair(unittest.TestCase):
    def test_repairs_unclosed_string_array_and_object(self) -> None:
        res = repair_json('{"name": "alpha", "items": ["one", "tw')
        self.assertTrue(res.was_repaired)
        self.assertFalse(res.is_complete)
        self.assertEqual(res.parsed, {"name": "alpha", "items": ["one", "tw"]})

    def test_strips_partial_escape_and_unicode_escape(self) -> None:
        res1 = repair_json('{"msg": "hello\\')
        self.assertEqual(res1.parsed, {"msg": "hello"})
        res2 = repair_json('{"msg": "hi\\u00')
        self.assertEqual(res2.parsed, {"msg": "hi"})

    def test_handles_dangling_key_and_missing_value_after_colon(self) -> None:
        res1 = repair_json('{"a": 1, "pend')
        self.assertEqual(res1.parsed, {"a": 1})
        res2 = repair_json('{"a": 1, "pending":')
        self.assertEqual(res2.parsed, {"a": 1, "pending": None})
        res3 = repair_json('{"a": 1, "pending"')
        self.assertEqual(res3.parsed, {"a": 1})

    def test_completes_partial_booleans_and_trims_partial_numbers(self) -> None:
        self.assertEqual(repair_json('{"ok": tr').parsed, {"ok": True})
        self.assertEqual(repair_json('{"skip": fal').parsed, {"skip": False})
        self.assertEqual(repair_json('{"x": 12.').parsed, {"x": 12})
        self.assertEqual(repair_json('{"x": -').parsed, {"x": None})

    def test_incremental_sse_stream_repairer(self) -> None:
        sse = (
            'data: {"choices":[{"delta":{"content":"{\\"k\\": "}}]}\n'
            'data: {"choices":[{"delta":{"content":"[1, 2,"}}]}\n'
            'data: [DONE]\n'
        )
        extracted = extract_sse_content(sse)
        self.assertEqual(extracted, '{"k": [1, 2,')
        repairer = StreamJsonRepairer()
        r1 = repairer.feed('{"k": [1,')
        self.assertEqual(r1.parsed, {"k": [1]})
        r2 = repairer.feed(' 2]}')
        self.assertTrue(r2.is_complete)
        self.assertEqual(r2.parsed, {"k": [1, 2]})

    def test_error_handling_for_empty_or_unrepairable_input(self) -> None:
        with self.assertRaises(JsonRepairError):
            repair_json("   ")
        with self.assertRaises(JsonRepairError):
            repair_json("not json at all")

    def test_cli_demo_json(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli_main(["--demo", "--json"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertTrue(data["demo"])
        self.assertEqual(data["result"]["parsed"]["task"], "deploy")
        self.assertTrue(data["result"]["parsed"]["ok"])


if __name__ == "__main__":
    unittest.main()
