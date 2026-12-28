# Viva Guide — Self-Correcting Calculator Agent

## Main example: convert 2.5 hrs to min

| Step | What happens | Assignment concept |
|---|---|---|
| 1 | HTTP API rejects abbreviated unit names | Action, actual error, reflection |
| 2 | normalize_units changes hrs to hour and min to minute | Corrective action |
| 3 | API accepts canonical names and returns 60 | Retry and successful observation |
| 4 | multiply(2.5, 60) returns 150 | Math tool execution |
| 5 | verify_result checks 150 / 60 = 2.5 | Verification |
| 6 | finish returns 150 minutes | Termination |

### What is ReAct?
Reasoning/decision plus acting: choose the next tool, execute it, observe its
actual result, and repeat until the problem is solved or the limit is reached.

### What is reflection?
Analyze an actual error or failure, propose a corrective action, and use that
information to guide the next step. It is more than printing an error message.

### Why did step 1 fail?
The actual HTTP API accepts canonical singular unit names such as hour and
minute. The user's abbreviations are not valid API arguments. It returns HTTP
400 UNKNOWN_UNIT. This is a genuine interface-validation failure.

### What is dynamic recovery?
The subsequent action depends on the observed error. Here, the planner
requests normalization, retries the API with normalized units, and continues.
The same workflow handles other known aliases; the error is not hardcoded
or manually forced for a particular numeric answer.

### What is an observation?
The real result or actual error returned by a tool after execution.

### What is a tool?
An ordinary Python callable that performs a specific operation (such as
multiply) or an HTTP client that calls the conversion-factor API.

### How is the result verified?
For a conversion, the local verifier uses the original task and known base
unit factors, then performs a reverse conversion to reproduce the original
amount. For arithmetic, it checks against the reference arithmetic result.

### How many iterations?
Default maximum 12; this offline recovery case needs 6. Reflection occurs
inside step 1, and the corrective action is step 2. The verified finish is
step 6; unused steps do not run.

### Why not always use 12?
The engine stops once the answer is verified and the planner finishes.

### What happens if recovery is impossible?
Division by zero has no valid numerical result. The agent records the real
error, reflects, and stops safely rather than changing the question.

### Why pure Python?
Every part uses Python's standard library, and the control loop, state,
tools, error handling, and reflection are implemented explicitly.

### Offline vs LLM planner?
Offline is a deterministic rule-based decision system, not a model. Ollama
is an actual language-model integration that selects actions and reflects
using the recorded observations. Both run through the same control engine.
The offline demo has been tested. The live Ollama model requires testing on
the presentation machine.

### Short English project explanation

"Our project implements a custom ReAct and reflection engine in pure Python.
The agent chooses a tool, executes it, observes the result and repeats.
When the conversion API rejects abbreviated unit names, the agent analyzes
the error, normalizes the unit names, and retries the API. It calculates the
answer using a real mathematical tool, verifies the answer, and terminates.
A configurable maximum iteration limit prevents infinite loops."


## New live-clock example

User: Convert current time in Pakistan to minutes.

| Step | Actual action |
|---|---|
| 1 | Clock API rejects Pakistan as a noncanonical identifier, reflection |
| 2 | normalize_timezone maps Pakistan to Asia/Karachi |
| 3 | Retry and receive a genuine runtime clock timestamp |
| 4 | Multiply captured hour by 60 |
| 5 | Add captured minutes |
| 6 | Verify from the exact same timestamp |
| 7 | Finish |

If the time happened to be 9:15 PM, the answer would be 21 × 60 + 15 = 1275
whole minutes since midnight. The program reads the actual runtime clock:
the example value is not hardcoded. Using Asia/Karachi directly succeeds
without error, so reflection is not required. The server runs locally and
uses the computer's clock, not a third-party website.


## Groq Cloud vs Ollama

The default LLM provider is Groq Cloud (openai/gpt-oss-20b), chosen because it
does not require running a local model on a slow laptop. The API is a model
interface only: our custom control loop, actual tools, observations,
reflection invocation and verification remain pure Python. Live Groq tests
need your own API key; the included mocked HTTP protocol tests do not count
as a live LLM demo.
