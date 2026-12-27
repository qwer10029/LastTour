import json
import unittest
from unittest.mock import Mock

from lasttour_mcp.judge import judge_screenshot, parse_verdict

PASS = {"passed": True, "severity": "none", "defects": []}
DEFECT = {
    "category": "ui_overlap",
    "location": "top right",
    "description": "The timer covers the fuel counter.",
    "suggested_fix": "Reserve a separate row for the timer.",
}
FAIL = {"passed": False, "severity": "high", "defects": [DEFECT]}


class VerdictTests(unittest.TestCase):
    def test_pass(self):
        self.assertEqual(parse_verdict(json.dumps(PASS)).model_dump(), PASS)

    def test_injected_reviewer(self):
        review = Mock(return_value=json.dumps(FAIL))
        result = judge_screenshot(b"fixture", review)
        review.assert_called_once_with(b"fixture")
        self.assertEqual(result.model_dump(), FAIL)

    def test_reject_invalid_schema_and_inconsistent_decisions(self):
        for bad in [
            {**PASS, "passed": "true"},
            {**PASS, "passed": 1},
            {**PASS, "notes": "fine"},
            {**PASS, "severity": "low"},
            {**FAIL, "severity": "unknown"},
            {**FAIL, "passed": True},
            {**FAIL, "defects": []},
            {**FAIL, "defects": [{"category": "ui_overlap"}]},
            {**FAIL, "defects": [{**DEFECT, "location": "  "}]},
            {**FAIL, "defects": [{**DEFECT, "extra": "?"}]},
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_verdict(json.dumps(bad))

    def test_reject_non_json_and_trailing_prose(self):
        for text in ["not json", "{}", "[]", json.dumps(PASS) + " looks good"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_verdict(text)
