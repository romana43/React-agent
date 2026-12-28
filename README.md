#### 2025-MS-AI-1  -  MOMENA MAHNOOR
#### 2025-MS-AI-5  -  AQSA ILYAS
#### 2025-MS-AI-28 -  ROMANA AFZAL

# Project 2 — Custom ReAct & Reflection Engine from Scratch
## Self-Correcting Calculator, Unit Conversion and Clock Agent

A pure-Python learning project with simple mathematics, a custom bounded ReAct
loop, actual tool execution, a real local HTTP API, observation-based reflection,
recovery, verification, and clear console output. No agent framework, no pip
dependencies, no eval, and no external API key.

### Why this example?
It keeps the mathematics easy: 2.5 hours = 150 minutes. The interesting
part is the engine, not a complicated mathematical algorithm.

### Main demonstration: genuine error and dynamic recovery

```powershell
python main.py --offline "convert 2.5 hrs to min" --report execution_report.txt
```

The actual API only accepts canonical singular unit names. It rejects abbreviations
such as hrs and min with HTTP 400 UNKNOWN_UNIT. The tool error is recorded.
Reflection proposes normalization. The next action translates those aliases to
hour and minute, the following action retries the API and obtains the real
conversion factor 60, and the arithmetic multiply tool computes 150. The verifier
checks the original calculation and reverse conversion: 150 / 60 = 2.5. Only then
can finish return the verified answer.

The example is **not a fabricated error** or a prerecorded transcript. The
strict unit-name API contract is a deliberate interface design. Any supported
abbreviation or plural name can be normalized using the same logic. Canonical
names can succeed with no recovery, for example `convert 3 hour to minute`.

### More examples

```powershell
python main.py --offline "average of 10, 20, 30, 40, 50"
python main.py --offline "add 5 and 6"
python main.py --offline "subtract 5 from 20"
python main.py --offline "multiply 6 by 7"
python main.py --offline "divide 150 by 5"
python main.py --offline "20% of 150"
python main.py --offline "convert 3 km to m"
python main.py --offline "divide 10 by 0"
```

For divide-by-zero the actual tool rejects the invalid calculation, reflection
identifies the reason and the agent safely stops. It does not change the user's
question or invent a numerical solution. The CLI returns a nonzero exit code for
an unsolved/invalid request. Incompatible dimensions and unsupported unit names
also stop safely.

## Live LLM mode

The default planner is now Groq Cloud via standard-library HTTP.  
Ollama remains optional via --provider ollama.

## Loop and safety

Default maximum action count: 12. Change it using `--max-steps 20`.
Each iteration selects an action, executes it and records the observation.
If the action fails, a separate reflection is recorded in that same iteration.
The next iteration uses the history. A final answer requires verification;
a conversion also requires successful API factor retrieval for the requested
units. Unknown or unverified answers must not be presented as successful.
A proven impossible request may stop safely, and the maximum step limit
prevents indefinite retries.

## File structure

- main.py: Command-line input, start local API, choose planner, report.
- tasks.py: Parse a limited, documented set of simple questions.
- tools.py: Actual math functions, unit normalization, and verification.
- api_tool.py: Local HTTP server and real HTTP client.
- planners.py: Rule-based, Groq Cloud and Ollama planners/reflection.
- agent.py: State, custom loop, tool selection/execution, error handling, reflection, termination.
- reporter.py: Format real actions, observations, corrections and summary.
- tests/: Automated tests.
- examples/: Actual execution reports and JSON traces.

## Scope and limitations

Supported input grammar is intentionally limited to the example formats above:
basic arithmetic, percentages, averages of comma-separated numbers, and
one unit conversion at a time, and current-time conversion to whole minutes or seconds since local midnight. Supported units: time (second/minute/hour),
length (centimeter/meter/kilometer), and mass (gram/kilogram), including
common aliases and plurals. Temperature and arbitrary natural-language word
problems are out of scope. Numeric results use finite Python floats and
verification uses a small tolerance. The API is a real localhost service
implemented inside the project, not an external data provider. It supplies
the conversion factor; the actual local calculation and verification are
separate tools. The model never executes arbitrary Python supplied by a user.


## New: real-time clock and elapsed-time calculations

```powershell
python main.py --offline "convert current time in Pakistan to minutes" --report time_report.txt --trace time_trace.json
```

The actual local HTTP API exposes POST /current-time, in addition to the
conversion-factor endpoint. It reads the computer's real runtime clock using
datetime.now, converts it to the requested supported timezone, and returns a
timestamp plus its hour, minute and second components. No time value is
hardcoded. The user's computer must have an accurate system clock.

The primary demo uses the location name Pakistan. The strict API requires
Asia/Karachi or UTC as its canonical identifier, so the first call receives an
actual HTTP 400 INVALID_TIMEZONE. Reflection proposes normalize_timezone; the
agent normalizes Pakistan into Asia/Karachi and retries. It multiplies the
captured hour by 60, adds the captured minute, and verifies using the **same**
captured timestamp. The answer is the whole number of minutes since midnight,
not a duration measured from the moment the program started.

Additional examples:

```powershell
python main.py --offline "convert current time in Asia/Karachi to minutes"
python main.py --offline "convert current time in Pakistan to seconds"
python main.py --offline "convert current time in UTC to seconds"
python main.py --offline "Get the current time in Pakistan and calculate how many minutes have passed since midnight."
```

Canonical identifiers work without an unnecessary reflection. The minutes
example with the Pakistan alias takes seven action steps; seconds takes one
more arithmetic action. Results can change between runs. Verification always
uses the same timestamp that was captured by the API, so it does not fail
merely because time advanced during execution.

The clock service uses fixed UTC+05:00 for present-day Pakistan and UTC+00:00
for UTC, avoiding external timezone packages on Windows. It supports only
those two zones and their listed aliases; historical timezone changes and
other regions are out of scope. This is a real localhost HTTP API using the
system clock, not an external time-data provider. Offline clock runs and
actual HTTP tests have passed. Live Ollama mode still needs testing:

```powershell
python main.py --provider ollama "convert current time in Pakistan to minutes" --model qwen2.5:3b
```

Run an actual LLM-based question:

```powershell
python main.py "convert current time in Pakistan to minutes"
```

When GROQ_API_KEY is absent, an interactive terminal asks for it using hidden
input (nothing is printed while typing/pasting). Paste it there, never in
chat or source code. The default model is openai/gpt-oss-20b. You can also
run only `python main.py` and answer the prompts.

More examples:

```powershell
python main.py "average of 10, 20, 30, 40, 50"
python main.py "convert 2.5 hrs to min" --report groq_report.txt --trace groq_trace.json
python main.py --offline "convert 2.5 hrs to min"
python main.py --provider ollama "convert 2.5 hrs to min" --model qwen2.5:3b
```

The adapter follows Groq's official chat completions documentation:
https://console.groq.com/docs/api-reference
and JSON object mode documentation:
https://console.groq.com/docs/structured-outputs
