"""Actual Ollama JSON planner and an honest, generic offline decision policy."""
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


class OfflinePlanner:
    @staticmethod
    def action(name, args=None, purpose=""):
        return {"action": name, "args": args or {}, "purpose": purpose}

    def choose(self, state):
        a = self.action
        task = state.task
        op = task["operation"]
        if state.verified is not None:
            return a("finish", purpose="Return the verified answer.")
        outcomes = [e for e in state.history if e["event"] in ("observation","error")]
        last = outcomes[-1] if outcomes else None
        if op == "current_time":
            return self.clock_action(state, outcomes, last)
        if last and last["event"] == "error":
            code = last["code"]
            if code == "UNKNOWN_UNIT" and op == "convert":
                return a("normalize_units", {k:task[k] for k in ("from_unit","to_unit")}, "Translate aliases into API-supported names.")
            if code in ("DIVISION_BY_ZERO","UNSUPPORTED_UNIT","INCOMPATIBLE_UNITS"):
                return a("stop", purpose="Explain why the original request cannot be completed.")
            if code in ("API_ERROR","API_REQUIRED","WRONG_UNITS") and op == "convert":
                normalized = next((e["result"] for e in reversed(outcomes) if e.get("tool")=="normalize_units" and e["event"]=="observation"), None)
                return a("get_conversion_factor", normalized or {k:task[k] for k in ("from_unit","to_unit")}, "Retry conversion API.")
            if code == "VERIFICATION_FAILED":
                last = None  # Recalculate using original task rather than the rejected candidate.
        if op == "convert":
            if last and last.get("tool") == "normalize_units":
                return a("get_conversion_factor",last["result"],"Retry the API with corrected unit names.")
            if state.factor is None:
                return a("get_conversion_factor",{k:task[k] for k in ("from_unit","to_unit")},"Request the conversion factor from the actual HTTP API.")
            if last and last.get("tool") == "multiply":
                return a("verify_result",purpose="Check the computed conversion against the original question.")
            return a("multiply",{"a":task["value"],"b":state.factor["factor"]},"Multiply the input value by the API conversion factor.")
        if op == "average":
            if last and last.get("tool") == "divide":
                return a("verify_result",purpose="Check the calculated average.")
            if last and last.get("tool") == "sum_values":
                return a("divide",{"a":last["result"]["value"],"b":last["result"]["count"]},"Divide the total by the count.")
            return a("sum_values",{"values":task["values"]},"Calculate the sum and count.")
        if last and last.get("tool") == op:
            return a("verify_result",purpose="Independently verify the mathematical result.")
        return a(op,{k:v for k,v in task.items() if k!="operation"},"Execute the requested arithmetic operation.")

    def clock_action(self, state, outcomes, last):
        a = self.action
        task = state.task
        if last and last["event"] == "error":
            code = last["code"]
            if code == "INVALID_TIMEZONE":
                return a("normalize_timezone", {"timezone":task["timezone"]}, "Translate the location to the API timezone identifier.")
            if code == "UNSUPPORTED_TIMEZONE":
                return a("stop", purpose="Explain supported timezones; do not guess the location.")
        if state.clock is None:
            normalized = next((event["result"] for event in reversed(outcomes)
                               if event.get("tool")=="normalize_timezone" and event["event"]=="observation"),None)
            return a("get_current_time",normalized or {"timezone":task["timezone"]},"Retrieve the real current clock through HTTP.")
        # Only use observations following the same captured clock snapshot.
        start = max(i for i,e in enumerate(outcomes) if e.get("tool")=="get_current_time" and e["event"]=="observation")
        calculated = [e for e in outcomes[start+1:] if e["event"]=="observation" and e.get("tool") in ("multiply","add","sum_values")]
        h,m,s = (state.clock[k] for k in ("hour","minute","second"))
        if last and last.get("code")=="VERIFICATION_FAILED":
            return a("get_current_time",{"timezone":state.clock["timezone"]},"Refresh snapshot and recalculate after verification failure.")
        if task["unit"]=="minute":
            if not calculated:
                return a("multiply",{"a":h,"b":60},"Convert the captured hours into minutes.")
            if len(calculated)==1:
                return a("add",{"a":calculated[0]["result"]["value"],"b":m},"Add the captured minute component.")
        else:
            if not calculated:
                return a("multiply",{"a":h,"b":3600},"Convert captured hours into seconds.")
            if len(calculated)==1:
                return a("multiply",{"a":m,"b":60},"Convert captured minutes into seconds.")
            if len(calculated)==2:
                return a("sum_values",{"values":[calculated[0]["result"]["value"],calculated[1]["result"]["value"],s]},"Add hours, minutes, and seconds components.")
        return a("verify_result",purpose="Verify against the same captured clock, not a new time reading.")

    def reflect(self, state):
        error = state.history[-1]
        corrections = {
            "INVALID_TIMEZONE": "Call normalize_timezone, then retry the actual clock API.",
            "UNSUPPORTED_TIMEZONE": "Stop safely; ask for a supported timezone.",
            "CLOCK_REQUIRED": "Retrieve the current time before verification.",
            "UNKNOWN_UNIT": "Call normalize_units, then retry the conversion API with canonical names.",
            "UNSUPPORTED_UNIT": "Stop and request a supported unit; do not guess the user's intended unit.",
            "INCOMPATIBLE_UNITS": "Stop: units from different dimensions cannot be converted.",
            "DIVISION_BY_ZERO": "Stop safely; division by zero is undefined.",
            "API_ERROR": "Retry the actual API call within the remaining step budget.",
            "VERIFICATION_FAILED": "Recalculate the candidate using the original question.",
            "API_REQUIRED": "Get the conversion factor from the API first.",
        }
        return {"diagnosis":error["message"],"correction":corrections.get(error["code"],"Choose a valid tool and arguments using the task and history.")}


INSTRUCTIONS = """You are a tool-selecting calculator agent. Return one JSON object only.
Available actions:
add, subtract, multiply, divide: args {"a":number,"b":number}
percentage: args {"percent":number,"amount":number}
sum_values: args {"values":[numbers]}
get_conversion_factor: args {"from_unit":"text","to_unit":"text"}
normalize_units: args {"from_unit":"text","to_unit":"text"}
get_current_time: args {"timezone":"text"}
normalize_timezone: args {"timezone":"text"}
verify_result, finish, stop: args {}
For current_time tasks, call get_current_time first. The actual clock API accepts
Asia/Karachi and UTC; normalize aliases and retry if INVALID_TIMEZONE occurs.
Use captured hour * 60 + minute for whole minutes since midnight, or
hour * 3600 + minute * 60 + second for whole seconds. Use actual arithmetic tools.
Verify against the same snapshot. Do not invent a time reading.
For a conversion, obtain the factor via the actual HTTP API before multiplying.
The API expects canonical singular unit names. If the API reports UNKNOWN_UNIT,
use normalize_units and retry with its actual result. You may normalize first
if appropriate. For averages use sum_values then divide by the actual count.
Use only actual observations. Verify the computed candidate before finish.
For impossible input such as zero division or incompatible units, use stop after
observing and reflecting on the failure. Never fabricate tool output or change
the user's task. Give a short action purpose, not detailed reasoning.
"""


class OllamaPlanner:
    def __init__(self, model, url="http://127.0.0.1:11434"):
        self.model, self.url = model, url.rstrip("/")+"/api/chat"

    def ask(self, instruction, state):
        payload = {"model":self.model,"stream":False,"format":"json",
                   "messages":[{"role":"system","content":INSTRUCTIONS+"\n"+instruction},
                               {"role":"user","content":json.dumps(state.context())}],
                   "options":{"temperature":0}}
        request = Request(self.url,data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
        try:
            with urlopen(request, timeout=120) as response:
                result = json.load(response)
            return json.loads(result["message"]["content"])
        except HTTPError as exc:
            exc.close()
            raise RuntimeError(f"Ollama HTTP error: {exc.code}. Check the installed model.") from exc
        except (URLError,TimeoutError,ValueError,KeyError,TypeError) as exc:
            raise RuntimeError(f"Ollama unavailable or invalid response: {exc}") from exc

    def choose(self,state):
        return self.ask('Return {"action":"tool_name","args":{},"purpose":"brief purpose"}.',state)

    def reflect(self,state):
        return self.ask('Analyze the observed error and return {"diagnosis":"cause","correction":"next corrective action"}.',state)


class GroqPlanner:
    """Cloud LLM planner; direct HTTP client, no SDK or agent framework."""

    ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(self, api_key, model="openai/gpt-oss-20b"):
        if not isinstance(api_key, str) or not api_key.strip():
            raise ValueError("A Groq API key is required.")
        self._api_key = api_key.strip()
        self.model = model

    def ask(self, instruction, state):
        # Preserve actual recorded tool results and errors. Remove repetitive
        # purpose labels to keep requests lean for rate-limited cloud plans.
        context = state.context()
        context["history"] = [
            {k: v for k, v in event.items() if k != "purpose"}
            for event in context["history"]
        ]
        payload = {
            "model": self.model,
            "messages": [{
                "role": "user",
                "content": INSTRUCTIONS + "\n" + instruction + "\nActual state (JSON):\n" +
                           json.dumps(context, separators=(",", ":"), ensure_ascii=True)
            }],
            "response_format": {"type": "json_object"},
            "stream": False,
            "temperature": 0.6,
            "max_completion_tokens": 1024,
        }
        if self.model in ("openai/gpt-oss-20b", "openai/gpt-oss-120b"):
            payload["reasoning_effort"] = "low"
            payload["reasoning_format"] = "hidden"
        request = Request(
            self.ENDPOINT,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": "Bearer " + self._api_key,
                     "Content-Type": "application/json",
                     "Accept": "application/json",
                     "User-Agent": "SelfCorrectingCalculator/1.0"},
            method="POST"
        )
        try:
            with urlopen(request, timeout=60) as response:
                result = json.load(response)
        except HTTPError as exc:
            status = exc.code
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            # Identify Cloudflare's known error without printing response bodies.
            try:
                cloudflare_1010 = (
                    status == 403 and
                    b"error code: 1010" in exc.read(4096).lower()
                )
            except OSError:
                cloudflare_1010 = False
            finally:
                exc.close()
            # Never dump provider response bodies, request headers or API keys.
            if cloudflare_1010:
                detail = "Cloudflare error 1010: client signature blocked. Contact Groq support if this persists."
            elif status in (401,403):
                detail = "Check your Groq API key and account permissions."
            elif status == 429:
                detail = "Rate limit reached. Wait before running again."
                if retry_after and retry_after.isdigit():
                    detail += f" Suggested wait: {retry_after} seconds."
            elif status == 400:
                detail = "Request rejected. Check model availability and supported JSON mode."
            else:
                detail = "Groq request failed. Try again later."
            raise RuntimeError(f"Groq HTTP {status}: {detail}") from None
        except (URLError, TimeoutError, OSError, ValueError):
            raise RuntimeError("Groq connection failed or returned invalid data. Check your internet connection.") from None

        try:
            # Only the final structured answer is read, never reasoning tokens.
            content = result["choices"][0]["message"]["content"]
            decision = json.loads(content)
        except (KeyError, IndexError, TypeError, ValueError):
            raise RuntimeError("Groq returned an invalid structured answer.") from None
        if not isinstance(decision, dict):
            raise RuntimeError("Groq answer must be a JSON object.")
        return decision

    def choose(self, state):
        return self.ask('Return exactly one JSON action: {"action":"tool_name","args":{},"purpose":"brief purpose"}.', state)

    def reflect(self, state):
        return self.ask('Analyze the latest observed failure. Return only JSON: {"diagnosis":"cause","correction":"concrete next action"}.', state)
