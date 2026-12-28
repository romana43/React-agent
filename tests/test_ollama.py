"""HTTP protocol tests with explicit mocks, not live LLM demonstrations."""
import json
import unittest
from unittest.mock import patch, MagicMock
from agent import State
from planners import OllamaPlanner


class ModelProtocolTests(unittest.TestCase):
    @patch("planners.urlopen")
    def test_action(self, urlopen):
        response=MagicMock()
        response.read.return_value=json.dumps({"message":{"content":json.dumps({"action":"add","args":{"a":2,"b":3},"purpose":"Add"})}}).encode()
        urlopen.return_value.__enter__.return_value=response
        result=OllamaPlanner("test").choose(State("add 2 and 3"))
        self.assertEqual(result["action"],"add")
        self.assertEqual(json.loads(urlopen.call_args.args[0].data)["format"],"json")

    @patch("planners.urlopen")
    def test_reflection_contains_actual_error(self,urlopen):
        response=MagicMock()
        response.read.return_value=json.dumps({"message":{"content":json.dumps({"diagnosis":"Invalid units","correction":"Normalize"})}}).encode()
        urlopen.return_value.__enter__.return_value=response
        state=State("convert 2 hrs to min",history=[{"event":"error","code":"UNKNOWN_UNIT"}])
        result=OllamaPlanner("test").reflect(state)
        self.assertEqual(result["correction"],"Normalize")
        self.assertIn("UNKNOWN_UNIT",urlopen.call_args.args[0].data.decode())
