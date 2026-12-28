import unittest
from agent import Agent
from api_tool import start_api, get_conversion_factor
from planners import OfflinePlanner
from tools import ToolError


class AgentTests(unittest.TestCase):
    def run_agent(self,question,steps=12,planner=None):
        with start_api() as url:
            return Agent(planner or OfflinePlanner(),url,steps).run(question)
    def test_real_http_error(self):
        with start_api() as url:
            with self.assertRaises(ToolError) as cm:
                get_conversion_factor(url,"hrs","min")
        self.assertEqual(cm.exception.code,"UNKNOWN_UNIT")
        self.assertIn("HTTP 400",str(cm.exception))
    def test_real_http_success(self):
        with start_api() as url:
            r=get_conversion_factor(url,"hour","minute")
        self.assertEqual(r["factor"],60)
        self.assertEqual(r["http_status"],200)
    def test_real_dynamic_recovery(self):
        state=self.run_agent("convert 2.5 hrs to min")
        self.assertEqual(state.status,"solved")
        self.assertEqual(state.verified["value"],150)
        self.assertEqual([e["tool"] for e in state.history if e["event"]=="action"],
                         ["get_conversion_factor","normalize_units","get_conversion_factor","multiply","verify_result","finish"])
        self.assertEqual(sum(e["event"]=="reflection" for e in state.history),1)
    def test_canonical_conversion_no_reflection(self):
        state=self.run_agent("convert 3 hour to minute")
        self.assertEqual(state.verified["value"],180)
        self.assertFalse(any(e["event"]=="reflection" for e in state.history))
    def test_average(self):
        state=self.run_agent("average of 10, 20, 30, 40, 50")
        self.assertEqual(state.verified["value"],30)
    def test_simple_add(self):
        self.assertEqual(self.run_agent("add 5 and 6").verified["value"],11)
    def test_division_by_zero(self):
        self.assertEqual(self.run_agent("divide 10 by 0").status,"cannot_solve")
    def test_incompatible_units(self):
        self.assertEqual(self.run_agent("convert 2 hour to kilogram").status,"cannot_solve")
    def test_unknown_unit(self):
        self.assertEqual(self.run_agent("convert 2 banana to min").status,"cannot_solve")
    def test_step_limit(self):
        self.assertEqual(self.run_agent("convert 2.5 hrs to min",2).status,"step_limit")
    def test_no_unverified_finish(self):
        class PrematurePlanner(OfflinePlanner):
            def choose(self,state):
                return self.action("finish")
        state=self.run_agent("add 1 and 2",2,PrematurePlanner())
        self.assertEqual(state.status,"step_limit")
        self.assertTrue(any(e.get("code")=="UNVERIFIED_ANSWER" for e in state.history))
    def test_no_premature_stop(self):
        class BadPlanner(OfflinePlanner):
            def choose(self,state):
                return self.action("stop")
        state=self.run_agent("add 1 and 2",2,BadPlanner())
        self.assertEqual(state.status,"step_limit")
        self.assertTrue(any(e.get("code")=="PREMATURE_STOP" for e in state.history))
