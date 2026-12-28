"""Simple deterministic math and unit tools. Standard library only."""
import math


class ToolError(Exception):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


# Canonical units: (dimension, equivalent amount of base unit).
UNITS = {
    "second": ("time", 1), "minute": ("time", 60), "hour": ("time", 3600),
    "meter": ("length", 1), "centimeter": ("length", .01), "kilometer": ("length", 1000),
    "gram": ("mass", 1), "kilogram": ("mass", 1000),
}
ALIASES = {
    "s": "second", "sec": "second", "secs": "second", "seconds": "second",
    "min": "minute", "mins": "minute", "minutes": "minute",
    "h": "hour", "hr": "hour", "hrs": "hour", "hours": "hour",
    "m": "meter", "meters": "meter", "metres": "meter", "metre": "meter",
    "cm": "centimeter", "centimeters": "centimeter", "centimetres": "centimeter",
    "km": "kilometer", "kilometers": "kilometer", "kilometres": "kilometer",
    "g": "gram", "grams": "gram", "kg": "kilogram", "kilograms": "kilogram",
}


def number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ToolError("INVALID_NUMBER", "Supply a real number, not text or a Boolean.")
    try:
        n = float(value)
    except OverflowError as exc:
        raise ToolError("INVALID_NUMBER", "Number is too large.") from exc
    if not math.isfinite(n):
        raise ToolError("INVALID_NUMBER", "Number must be finite.")
    return n


def add(a, b):
    return {"value": number(number(a) + number(b))}


def subtract(a, b):
    return {"value": number(number(a) - number(b))}


def multiply(a, b):
    return {"value": number(number(a) * number(b))}


def divide(a, b):
    a, b = number(a), number(b)
    if b == 0:
        raise ToolError("DIVISION_BY_ZERO", "Division by zero is mathematically undefined.")
    return {"value": number(a / b)}


def percentage(percent, amount):
    return {"value": number(number(percent) / 100 * number(amount))}


def sum_values(values):
    if not isinstance(values, list) or not 1 <= len(values) <= 100:
        raise ToolError("INVALID_LIST", "Provide 1 to 100 numbers.")
    return {"value": number(sum(number(v) for v in values)), "count": len(values)}


def normalize_unit(unit):
    if not isinstance(unit, str):
        raise ToolError("UNSUPPORTED_UNIT", "The unit must be text.")
    key = unit.strip().lower()
    normalized = ALIASES.get(key, key)
    if normalized not in UNITS:
        raise ToolError("UNSUPPORTED_UNIT", f"Unrecognized unit: {unit!r}. Please specify a supported unit.")
    return normalized


def normalize_units(from_unit, to_unit):
    return {"from_unit": normalize_unit(from_unit), "to_unit": normalize_unit(to_unit)}


def conversion_factor(from_unit, to_unit):
    """Strict API contract: only canonical spellings are accepted."""
    if not isinstance(from_unit, str) or not isinstance(to_unit, str) or from_unit not in UNITS or to_unit not in UNITS:
        raise ToolError("UNKNOWN_UNIT", f"API requires canonical unit names; got {from_unit!r} and {to_unit!r}.")
    source_dimension, source_size = UNITS[from_unit]
    target_dimension, target_size = UNITS[to_unit]
    if source_dimension != target_dimension:
        raise ToolError("INCOMPATIBLE_UNITS", f"Cannot convert {source_dimension} into {target_dimension}.")
    return {"from_unit": from_unit, "to_unit": to_unit, "factor": source_size / target_size}


TIMEZONES = {"Asia/Karachi": 5, "UTC": 0}
TIMEZONE_ALIASES = {"pakistan": "Asia/Karachi", "karachi": "Asia/Karachi",
                    "pk": "Asia/Karachi", "pkt": "Asia/Karachi",
                    "asia/karachi": "Asia/Karachi", "utc": "UTC", "gmt": "UTC"}


def normalize_timezone(timezone):
    if not isinstance(timezone, str) or timezone.strip().lower() not in TIMEZONE_ALIASES:
        raise ToolError("UNSUPPORTED_TIMEZONE", "Supported locations: Pakistan / Asia/Karachi or UTC.")
    return {"timezone": TIMEZONE_ALIASES[timezone.strip().lower()]}


def expected_answer(task, clock=None):
    """Reference calculation used for verification, never for planner selection."""
    kind = task["operation"]
    if kind == "current_time":
        zone = normalize_timezone(task["timezone"])["timezone"]
        if clock is None:
            raise ToolError("CLOCK_REQUIRED", "Retrieve the actual clock snapshot before calculating.")
        if clock["timezone"] != zone:
            raise ToolError("WRONG_TIMEZONE", "Captured clock timezone does not match the request.")
        h, m, sec = clock["hour"], clock["minute"], clock["second"]
        if task["unit"] == "minute":
            return h * 60 + m, "minute"
        return h * 3600 + m * 60 + sec, "second"
    if kind == "convert":
        source = normalize_unit(task["from_unit"])
        target = normalize_unit(task["to_unit"])
        if UNITS[source][0] != UNITS[target][0]:
            raise ToolError("INCOMPATIBLE_UNITS", "The units measure different dimensions.")
        return number(task["value"] * UNITS[source][1] / UNITS[target][1]), target
    if kind == "average":
        return number(sum(task["values"]) / len(task["values"])), None
    if kind == "percentage":
        return number(task["amount"] * (task["percent"] / 100)), None
    a, b = task["a"], task["b"]
    if kind == "add":
        return number(a+b), None
    if kind == "subtract":
        return number(a-b), None
    if kind == "multiply":
        return number(a*b), None
    if kind == "divide":
        if b == 0:
            raise ToolError("DIVISION_BY_ZERO", "There is no valid result for division by zero.")
        return number(a/b), None
    raise ToolError("UNSUPPORTED_OPERATION", "Unsupported calculation.")


def verify_result(task, candidate, clock=None):
    if candidate is None:
        raise ToolError("NO_CANDIDATE", "Execute a calculation tool before verification.")
    expected, unit = expected_answer(task, clock)
    if not math.isclose(number(candidate), expected, rel_tol=1e-9, abs_tol=1e-10):
        raise ToolError("VERIFICATION_FAILED", f"Candidate {candidate:g} does not match the independently checked result.")
    result = {"verified": True, "value": candidate, "unit": unit}
    if task["operation"] == "current_time":
        result.update({"check": "Calculate from the same clock snapshot",
                       "captured_at": clock["captured_at"],
                       "timezone": clock["timezone"],
                       "reference_value": expected,
                       "scope": "Whole minutes since local midnight" if unit=="minute" else "Whole seconds since local midnight"})
    elif task["operation"] == "convert":
        source, target = normalize_unit(task["from_unit"]), normalize_unit(task["to_unit"])
        reverse = candidate * UNITS[target][1] / UNITS[source][1]
        if not math.isclose(reverse, task["value"], rel_tol=1e-9, abs_tol=1e-10):
            raise ToolError("VERIFICATION_FAILED", "Reverse conversion does not reproduce the original amount.")
        result.update({"check": "Reverse conversion", "reverse_value": reverse, "original_value": task["value"]})
    else:
        result.update({"check": "Reference arithmetic", "reference_value": expected})
    return result


MATH_TOOLS = {
    "add": add, "subtract": subtract, "multiply": multiply, "divide": divide,
    "percentage": percentage, "sum_values": sum_values, "normalize_units": normalize_units, "normalize_timezone": normalize_timezone,
}
