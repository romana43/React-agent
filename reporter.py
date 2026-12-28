"""Readable classroom output, generated only from actual execution events."""
import json
import textwrap

LINE = "=" * 76
RULE = "-" * 76


def pretty(value):
    if isinstance(value, bool):
        return "YES" if value else "NO"
    if isinstance(value, float):
        return f"{value:.12g}"
    if isinstance(value, list):
        return "[" + ", ".join(pretty(item) for item in value) + "]"
    if isinstance(value, dict):
        return ", ".join(f"{k}={pretty(v)}" for k,v in value.items()) or "None"
    return str(value) if value is not None else "None"


class Reporter:
    def __init__(self, max_steps, output=print, raw=False):
        self.max_steps, self.output, self.raw = max_steps, output, raw
        self.lines, self.current_step = [], None

    def line(self, text=""):
        self.lines.append(text)
        self.output(text)

    def field(self, name, value):
        prefix = f"  {name:<18}: "
        parts = textwrap.wrap(pretty(value), width=76-len(prefix), break_long_words=False) or [""]
        self.line(prefix+parts[0])
        for part in parts[1:]:
            self.line(" "*len(prefix)+part)

    def start(self, question, planner, url):
        self.line(LINE)
        self.line("PROJECT 2 | CUSTOM ReAct & REFLECTION ENGINE")
        self.line("Self-Correcting Calculator, Unit Conversion and Clock Agent")
        self.line(LINE)
        self.field("Question",question)
        self.field("Planner",planner)
        self.field("Maximum steps",self.max_steps)
        self.field("Local HTTP API",url.rsplit("/",1)[0])
        self.line()
        self.line("Plan -> Action -> Observation -> Reflection (if error) -> Repeat")

    def __call__(self, event):
        kind = event["event"]
        if self.raw:
            self.line(json.dumps(event,ensure_ascii=True))
            return
        step = event.get("step")
        if step is not None and step != self.current_step:
            self.current_step = step
            self.line()
            self.line(RULE)
            self.line(f" STEP {step:02d} / {self.max_steps:02d}")
            self.line(RULE)
        if kind == "action":
            self.field("PLAN",event.get("purpose",""))
            self.field("ACTION / TOOL",event.get("tool"))
            self.field("Arguments",event.get("args",{}))
        elif kind == "observation":
            self.field("OBSERVATION","SUCCESS")
            for name,value in event["result"].items():
                labels = {"http_status":"HTTP status","from_unit":"Source unit","to_unit":"Target unit",
                          "value":"Calculated value","factor":"Conversion factor","count":"Number count",
                          "request":"HTTP request","verified":"Verified","unit":"Result unit",
                          "check":"Verification method","reverse_value":"Reverse conversion","original_value":"Original value","reference_value":"Reference result","captured_at":"Captured timestamp","hour":"Clock hour","minute":"Clock minute","second":"Clock second","timezone":"Timezone","source":"Time source","scope":"Result meaning"}
                self.field(labels.get(name,name),value)
        elif kind == "error":
            self.field("OBSERVATION","FAILED")
            self.field("ERROR CODE",event["code"])
            self.field("Error details",event["message"])
        elif kind == "reflection":
            self.field("REFLECTION",event["diagnosis"])
            self.field("CORRECTION",event["correction"])
        elif kind == "final":
            self.field("OBSERVATION","Verified finish accepted")
        else:
            self.field(kind.upper(),event.get("message",""))

    def summary(self,state):
        self.line()
        self.line(LINE)
        self.line("EXECUTION SUMMARY")
        self.line(LINE)
        self.line("  STEP  TOOL                         RESULT")
        self.line("  "+"-"*64)
        errors=[e for e in state.history if e["event"]=="error"]
        reflections=[e for e in state.history if e["event"]=="reflection"]
        observations=[e for e in state.history if e["event"]=="observation"]
        for e in state.history:
            if e["event"]!="action":
                continue
            step=e["step"]
            if any(x.get("step")==step for x in errors):
                outcome="ERROR + REFLECTION" if any(x.get("step")==step for x in reflections) else "ERROR"
            elif any(x.get("step")==step for x in observations):
                outcome="SUCCESS"
            elif e["tool"]=="finish" and state.status=="solved":
                outcome="VERIFIED FINISH"
            elif e["tool"]=="stop" and state.status=="cannot_solve":
                outcome="SAFE STOP"
            else:
                outcome="INCOMPLETE"
            self.line(f"  {step:<6}{str(e['tool']):<29}{outcome}")
        steps=max((e.get("step",0) for e in state.history),default=0)
        self.field("Steps used",f"{steps} / {self.max_steps}")
        self.field("Errors detected",len(errors))
        self.field("Reflections",len(reflections))
        self.field("Successful calls",len(observations))
        self.field("Recovery",("SUCCESS" if state.status=="solved" else "SAFE STOP" if state.status=="cannot_solve" else "NOT COMPLETED") if errors else "Not needed")
        api_ok = any(e.get("tool")=="get_conversion_factor" and e["event"]=="observation" for e in state.history)
        self.field("API factor request","SUCCESS" if api_ok else "Not completed" if state.task.get("operation")=="convert" else "Not required")
        if state.task.get("operation")=="current_time":
            self.field("Clock API request","SUCCESS" if state.clock else "Not completed")
        self.field("Verification","PASSED" if state.verified else "Not confirmed")
        self.line(LINE)
        self.line("FINAL RESULT")
        self.line(LINE)
        if state.status=="solved":
            value = pretty(state.verified["value"])
            unit = state.verified.get("unit") or ""
            if unit and abs(state.verified["value"]) != 1:
                unit += "s"
            self.field("Answer",f"{value} {unit}".strip())
            if state.task.get("operation")=="current_time":
                self.field("Captured timestamp",state.verified["captured_at"])
                self.field("Meaning",state.verified["scope"])
            self.field("Status","SOLVED AND VERIFIED")
        else:
            self.field("Status",state.status.replace("_"," ").upper())
            self.field("Answer","No verified numerical result.")
        self.line(LINE)
