"""Small, documented question parser; no arbitrary code evaluation."""
import re
from tools import ToolError, number

N = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)"
UNIT = r"[A-Za-z]+"
HELP = ("Try: 'average of 10, 20, 30', 'add 4 and 5', 'subtract 5 from 20', "
        "'multiply 6 by 7', 'divide 150 by 5', '20% of 150', 'convert 2.5 hrs to min', or 'convert current time in Pakistan to minutes'.")


def parse_question(question):
    if not isinstance(question, str) or len(question) > 1000:
        raise ToolError("INVALID_INPUT", "Enter a question of at most 1000 characters.")
    q = question.strip().rstrip("?.").strip()
    q = re.sub(r"^(?:calculate|find|what is)\s+(?:the\s+)?", "", q, flags=re.I)
    def match(pattern):
        return re.fullmatch(pattern, q, flags=re.I)
    def num(s):
        return number(float(s))
    # Current clock questions use one captured time, not a hardcoded number.
    for pattern in [
        r"(?:convert\s+)?(?:the\s+)?current time in ([A-Za-z/]+)\s+(?:to|into)\s+(minutes?|seconds?)",
        r"get\s+(?:the\s+)?current time in ([A-Za-z/]+)\s+and\s+convert(?: it)?\s+(?:to|into)\s+(minutes?|seconds?)",
        r"get\s+(?:the\s+)?current time in ([A-Za-z/]+)\s+and\s+calculate how many (minutes?|seconds?) have passed since midnight",
    ]:
        m = match(pattern)
        if m:
            return {"operation": "current_time", "timezone": m[1], "unit": m[2].lower().rstrip("s")}
    m = match(rf"convert\s+({N})\s+({UNIT})\s+to\s+({UNIT})")
    if m:
        return {"operation": "convert", "value": num(m[1]), "from_unit": m[2], "to_unit": m[3]}
    m = match(r"average\s+of\s+(.+)")
    if m:
        items = re.split(r"\s*,\s*|\s+and\s+", m[1])
        if not 1 <= len(items) <= 100 or not all(re.fullmatch(N, item.strip()) for item in items):
            raise ToolError("INVALID_LIST", "Average needs 1 to 100 comma-separated numbers.")
        return {"operation": "average", "values": [num(item) for item in items]}
    for operation, pattern, reverse in [
        ("add", rf"add\s+({N})\s+and\s+({N})", False),
        ("subtract", rf"subtract\s+({N})\s+from\s+({N})", True),
        ("multiply", rf"multiply\s+({N})\s+by\s+({N})", False),
        ("divide", rf"divide\s+({N})\s+by\s+({N})", False),
    ]:
        m = match(pattern)
        if m:
            a,b = num(m[1]),num(m[2])
            return {"operation": operation, "a": b if reverse else a, "b": a if reverse else b}
    m = match(rf"({N})\s*%\s+of\s+({N})")
    if m:
        return {"operation": "percentage", "percent": num(m[1]), "amount": num(m[2])}
    raise ToolError("UNSUPPORTED_QUESTION", HELP)
