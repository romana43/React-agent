"""Adapter contract tests using mocked cloud responses; no live credentials."""
import json
import unittest
from io import BytesIO
from unittest.mock import patch, MagicMock
from urllib.error import HTTPError
from agent import State
from planners import GroqPlanner


class GroqProtocolTests(unittest.TestCase):
    def fake_response(self, result):
        response = MagicMock()
        response.read.return_value = json.dumps({"choices": [{"message": {
            "content": json.dumps(result), "reasoning": "Not used by the agent"
        }}]}).encode()
        return response

    @patch("planners.urlopen")
    def test_action(self, urlopen):
        urlopen.return_value.__enter__.return_value = self.fake_response({
            "action":"get_current_time", "args":{"timezone":"Pakistan"}, "purpose":"Retrieve clock"})
        decision = GroqPlanner("test-placeholder").choose(State("convert current time in Pakistan to minutes"))
        request = urlopen.call_args.args[0]
        data = json.loads(request.data)
        self.assertEqual(decision["action"],"get_current_time")
        self.assertEqual(request.full_url,GroqPlanner.ENDPOINT)
        self.assertEqual(request.get_header("Authorization"),"Bearer test-placeholder")
        self.assertEqual(data["model"],"openai/gpt-oss-20b")
        self.assertEqual(data["response_format"],{"type":"json_object"})
        self.assertEqual(data["reasoning_effort"],"low")
        self.assertNotIn("test-placeholder",request.data.decode())

    @patch("planners.urlopen")
    def test_reflection(self,urlopen):
        urlopen.return_value.__enter__.return_value = self.fake_response({
            "diagnosis":"API rejected a timezone alias","correction":"Normalize timezone and retry"})
        state=State("convert current time in Pakistan to minutes",history=[{"event":"error","code":"INVALID_TIMEZONE","message":"HTTP 400"}])
        result=GroqPlanner("test-placeholder").reflect(state)
        self.assertIn("Normalize timezone",result["correction"])
        self.assertIn("INVALID_TIMEZONE",urlopen.call_args.args[0].data.decode())

    @patch("planners.urlopen")
    def test_rate_limit_redacts_response(self,urlopen):
        urlopen.side_effect=HTTPError(GroqPlanner.ENDPOINT,429,"Rate limit",
                                      {"Retry-After":"30"},BytesIO(b"secret not to print"))
        with self.assertRaises(RuntimeError) as cm:
            GroqPlanner("test-placeholder").choose(State("add 1 and 2"))
        self.assertIn("429",str(cm.exception))
        self.assertIn("30 seconds",str(cm.exception))
        self.assertNotIn("secret",str(cm.exception))

    @patch("planners.urlopen")
    def test_malformed_answer(self,urlopen):
        urlopen.return_value.__enter__.return_value = self.fake_response(["bad"])
        with self.assertRaises(RuntimeError):
            GroqPlanner("test-placeholder").choose(State("add 1 and 2"))
