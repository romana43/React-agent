"""Custom ReAct loop. No agent framework."""
from dataclasses import dataclass, field
from tasks import parse_question
from tools import MATH_TOOLS, ToolError, verify_result, expected_answer, normalize_unit, normalize_timezone
from api_tool import get_conversion_factor, get_current_time


@dataclass
class State:
    question: str
    task: dict = field(default_factory=dict)
    history: list = field(default_factory=list)
    candidate: float | None = None
    factor: dict | None = None
    clock: dict | None = None
    verified: dict | None = None
    status: str = "running"

    def context(self):
        return {"question": self.question, "task": self.task, "history": self.history,
                "candidate": self.candidate, "factor": self.factor, "clock": self.clock, "verified": self.verified}


class Agent:
    def __init__(self, planner, api_url, max_steps=12, emit=None):
        if max_steps < 1:
            raise ValueError("max_steps must be positive")
        self.planner, self.api_url, self.max_steps = planner, api_url, max_steps
        self.emit = emit or (lambda event: None)

    def record(self, state, kind, **data):
        event = {"event": kind, **data}
        state.history.append(event)
        self.emit(event)

    def run(self, question):
        state = State(question)
        try:
            state.task = parse_question(question)
        except ToolError as exc:
            self.record(state, "input_error", code=exc.code, message=str(exc))
            state.status = "invalid_input"
            return state
        for step in range(1, self.max_steps+1):
            try:
                decision = self.planner.choose(state)
            except Exception as exc:
                self.record(state, "planner_error", step=step, message=str(exc))
                state.status = "planner_error"
                return state
            try:
                if not isinstance(decision, dict):
                    raise ToolError("INVALID_ACTION", "Planner must return a JSON object.")
                name = decision.get("action")
                args = decision.get("args", {})
                self.record(state,"action",step=step,tool=name,args=args,purpose=str(decision.get("purpose",""))[:250])
                if not isinstance(name,str) or not isinstance(args,dict):
                    raise ToolError("INVALID_ARGUMENTS", "Use a registered tool name and argument object.")
                if name == "finish":
                    if state.verified is None:
                        raise ToolError("UNVERIFIED_ANSWER", "Verify the real computed candidate before finishing.")
                    state.status = "solved"
                    self.record(state, "final", step=step, **state.verified)
                    return state
                if name == "stop":
                    # A planner may not abandon a solvable task by asserting it is impossible.
                    try:
                        expected_answer(state.task,state.clock)
                    except ToolError as exc:
                        if exc.code in ("CLOCK_REQUIRED", "WRONG_TIMEZONE"):
                            raise ToolError("PREMATURE_STOP", "Retrieve the correct clock snapshot before giving up.") from exc
                        self.record(state,"stopped",step=step,code=exc.code,message=str(exc))
                        state.status = "cannot_solve"
                        return state
                    raise ToolError("PREMATURE_STOP", "The task has a valid result; continue solving.")
                if name == "get_current_time":
                    if state.task["operation"] != "current_time":
                        raise ToolError("WRONG_TOOL", "Clock API is only for live clock questions.")
                    state.clock = None
                    state.candidate = None
                    state.verified = None
                    try:
                        result = get_current_time(self.api_url, **args)
                    except TypeError as exc:
                        raise ToolError("INVALID_ARGUMENTS", str(exc)) from exc
                    if result["timezone"] != normalize_timezone(state.task["timezone"])["timezone"]:
                        raise ToolError("WRONG_TIMEZONE", "API snapshot is not in the requested timezone.")
                    state.clock = result
                elif name == "get_conversion_factor":
                    state.factor = None
                    state.verified = None
                    try:
                        result = get_conversion_factor(self.api_url, **args)
                    except TypeError as exc:
                        raise ToolError("INVALID_ARGUMENTS", str(exc)) from exc
                    # Validate factor units against original conversion question.
                    if state.task["operation"] != "convert":
                        raise ToolError("WRONG_TOOL", "Conversion factor is only for unit conversion.")
                    if result["from_unit"] != normalize_unit(state.task["from_unit"]) or result["to_unit"] != normalize_unit(state.task["to_unit"]):
                        raise ToolError("WRONG_UNITS", "The API response units do not match the question.")
                    state.factor = result
                elif name == "verify_result":
                    if args:
                        raise ToolError("INVALID_ARGUMENTS", "verify_result uses the engine's actual candidate and task.")
                    state.verified = None
                    if state.task["operation"] == "convert" and state.factor is None:
                        raise ToolError("API_REQUIRED", "Call the conversion API for the requested units before verifying.")
                    result = verify_result(state.task, state.candidate, state.clock)
                    state.verified = result
                elif name in MATH_TOOLS:
                    if name not in ("normalize_units", "normalize_timezone"):
                        state.verified = None
                        state.candidate = None
                    try:
                        result = MATH_TOOLS[name](**args)
                    except TypeError as exc:
                        raise ToolError("INVALID_ARGUMENTS", str(exc)) from exc
                    if "value" in result:
                        state.candidate = result["value"]
                else:
                    raise ToolError("UNKNOWN_TOOL", f"Unknown tool: {name}")
                self.record(state,"observation",step=step,tool=name,result=result)
            except ToolError as exc:
                self.record(state,"error",step=step,code=exc.code,message=str(exc))
                try:
                    reflection = self.planner.reflect(state)
                    if not isinstance(reflection,dict):
                        raise ValueError("Reflection must be a JSON object.")
                    self.record(state,"reflection",step=step,diagnosis=str(reflection.get("diagnosis",""))[:400],correction=str(reflection.get("correction",""))[:400])
                except Exception as error:
                    self.record(state,"planner_error",step=step,message=str(error))
                    state.status = "planner_error"
                    return state
        state.status = "step_limit"
        self.record(state,"stopped",message="Maximum step limit reached without a verified answer.")
        return state
