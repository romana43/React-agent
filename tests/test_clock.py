from datetime import datetime, timezone
import unittest
from api_tool import start_api, get_current_time
from agent import Agent
from planners import OfflinePlanner
from tasks import parse_question
from tools import ToolError, verify_result


class ClockTests(unittest.TestCase):
    def test_actual_timestamp_is_live(self):
        before=datetime.now(timezone.utc).timestamp()
        with start_api() as url:
            clock=get_current_time(url,"Asia/Karachi")
        after=datetime.now(timezone.utc).timestamp()
        captured=datetime.fromisoformat(clock["captured_at"]).timestamp()
        self.assertGreaterEqual(captured,before-1)  # ISO string has whole-second precision.
        self.assertLessEqual(captured,after)
        self.assertTrue(clock["captured_at"].endswith("+05:00"))
        self.assertEqual(clock["http_status"],200)

    def test_actual_http_failure(self):
        with start_api() as url:
            with self.assertRaises(ToolError) as cm:
                get_current_time(url,"Pakistan")
        self.assertEqual(cm.exception.code,"INVALID_TIMEZONE")
        self.assertIn("HTTP 400",str(cm.exception))

    def run_agent(self,q):
        with start_api() as url:
            return Agent(OfflinePlanner(),url).run(q)

    def test_minutes_with_recovery(self):
        state=self.run_agent("convert current time in Pakistan to minutes")
        self.assertEqual(state.status,"solved")
        self.assertEqual(state.verified["value"],state.clock["hour"]*60+state.clock["minute"])
        self.assertEqual(state.clock["captured_at"],state.verified["captured_at"])
        self.assertEqual([e["tool"] for e in state.history if e["event"]=="action"],
                         ["get_current_time","normalize_timezone","get_current_time","multiply","add","verify_result","finish"])
        self.assertTrue(any(e["event"]=="reflection" for e in state.history))

    def test_seconds_no_reflection_needed(self):
        state=self.run_agent("convert current time in Asia/Karachi to seconds")
        self.assertEqual(state.status,"solved")
        self.assertEqual(state.verified["value"],state.clock["hour"]*3600+state.clock["minute"]*60+state.clock["second"])
        self.assertFalse(any(e["event"]=="reflection" for e in state.history))

    def test_unsupported_timezone_safe_stop(self):
        state=self.run_agent("convert current time in Mars to minutes")
        self.assertEqual(state.status,"cannot_solve")
        self.assertIsNone(state.verified)

    def test_utc(self):
        state=self.run_agent("convert current time in UTC to minutes")
        self.assertEqual(state.status,"solved")
        self.assertEqual(state.clock["timezone"],"UTC")

    def test_verify_needs_actual_clock(self):
        with self.assertRaises(ToolError) as cm:
            verify_result(parse_question("convert current time in Pakistan to minutes"),150)
        self.assertEqual(cm.exception.code,"CLOCK_REQUIRED")

    def test_parser_long_question(self):
        task=parse_question("Get the current time in Pakistan and calculate how many minutes have passed since midnight.")
        self.assertEqual(task["operation"],"current_time")
        self.assertEqual(task["unit"],"minute")
