import json
import os
import unittest
from unittest.mock import patch

from lasttour_mcp.judge import Verdict, judge_screenshot
from lasttour_mcp.vlm import review_png


class ProviderTests(unittest.TestCase):
    @patch.dict(os.environ, {"OPENAI_API_KEY": "fixture"}, clear=True)
    @patch("lasttour_mcp.vlm.httpx.post")
    def test_strict_request_and_response(self, post):
        content = json.dumps({"passed": True, "severity": "none", "defects": []})
        post.return_value.json.return_value = {"choices": [{"message": {"content": content}}]}
        self.assertTrue(judge_screenshot(b"png", review_png).passed)
        request = post.call_args.kwargs["json"]
        schema = request["response_format"]["json_schema"]
        self.assertTrue(schema["strict"])
        self.assertEqual(schema["schema"], Verdict.model_json_schema())
        image = request["messages"][0]["content"][1]
        self.assertEqual(image["image_url"]["url"], "data:image/png;base64,cG5n")

    @patch.dict(os.environ, {}, clear=True)
    @patch("lasttour_mcp.vlm.httpx.post")
    def test_missing_key(self, post):
        with self.assertRaisesRegex(ValueError, "OPENAI_API_KEY"):
            review_png(b"fixture")
        post.assert_not_called()
