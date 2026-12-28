import unittest
from tools import add, subtract, multiply, divide, percentage, sum_values, normalize_units, verify_result, ToolError
from tasks import parse_question


class ToolTests(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(4,5)["value"],9)
    def test_subtract(self):
        self.assertEqual(subtract(20,5)["value"],15)
    def test_multiply(self):
        self.assertEqual(multiply(2.5,60)["value"],150)
    def test_divide(self):
        self.assertEqual(divide(150,5)["value"],30)
    def test_zero_division(self):
        with self.assertRaises(ToolError) as cm:
            divide(10,0)
        self.assertEqual(cm.exception.code,"DIVISION_BY_ZERO")
    def test_percentage(self):
        self.assertEqual(percentage(20,150)["value"],30)
    def test_sum(self):
        self.assertEqual(sum_values([10,20,30]),{"value":60,"count":3})
    def test_aliases(self):
        self.assertEqual(normalize_units("HRS","min"),{"from_unit":"hour","to_unit":"minute"})
    def test_unknown_units(self):
        with self.assertRaises(ToolError):
            normalize_units("bananas","minutes")
    def test_reverse_check(self):
        result=verify_result(parse_question("convert 2.5 hrs to min"),150)
        self.assertEqual(result["reverse_value"],2.5)
    def test_false_candidate(self):
        with self.assertRaises(ToolError):
            verify_result(parse_question("add 2 and 3"),6)
    def test_parser(self):
        self.assertEqual(parse_question("subtract 5 from 20"),{"operation":"subtract","a":20.0,"b":5.0})
        self.assertEqual(parse_question("average of 1, 2, 3")["values"],[1,2,3])
    def test_invalid_question(self):
        with self.assertRaises(ToolError):
            parse_question("anything arbitrary")
