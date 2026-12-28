"""Run the calculator agent in Windows PowerShell, macOS or Linux."""

import argparse
import json
import os
import sys

from getpass import getpass
from pathlib import Path

from api_tool import start_api
from agent import Agent
from planners import GroqPlanner, OllamaPlanner, OfflinePlanner
from reporter import Reporter


# Load API key from .env file
def load_env():
    env_file = Path(__file__).with_name(".env")

    if not env_file.exists():
        return

    for line in env_file.read_text(
        encoding="utf-8-sig"
    ).splitlines():

        name, separator, value = line.partition("=")

        if separator and name.strip() == "GROQ_API_KEY":

            key = value.strip().strip('"').strip("'")

            os.environ["GROQ_API_KEY"] = key


def main():

    parser = argparse.ArgumentParser(
        description="Custom ReAct self-correcting calculator"
    )

    parser.add_argument(
        "question",
        nargs="?",
        help="e.g. 'convert 2.5 hrs to min'"
    )

    parser.add_argument(
        "--offline",
        action="store_true",
        help="Use the rule-based planner, not an LLM"
    )

    parser.add_argument(
        "--provider",
        choices=["groq", "ollama", "offline"],
        default="groq",
        help="Groq is the default cloud LLM"
    )

    parser.add_argument(
        "--model",
        help="Override the selected provider model"
    )

    parser.add_argument(
        "--url",
        default=os.getenv(
            "OLLAMA_URL",
            "http://127.0.0.1:11434"
        ),
        help="Ollama endpoint"
    )

    parser.add_argument(
        "--max-steps",
        type=int,
        default=12
    )

    parser.add_argument(
        "--report",
        type=Path,
        help="Save formatted output as text"
    )

    parser.add_argument(
        "--trace",
        type=Path,
        help="Save actual event history as JSON"
    )

    parser.add_argument(
        "--raw",
        action="store_true"
    )

    args = parser.parse_args()

    if args.max_steps < 1:
        parser.error("--max-steps must be positive")

    provider = "offline" if args.offline else args.provider

    # Groq LLM mode
    if provider == "groq":

        load_env()

        model = args.model or os.getenv(
            "GROQ_MODEL",
            "openai/gpt-oss-20b"
        )

        api_key = os.getenv("GROQ_API_KEY", "")
        api_key = api_key.strip().strip('"').strip("'")

        if not api_key and sys.stdin.isatty():

            api_key = getpass(
                "Enter Groq API key (hidden input): "
            ).strip().strip('"').strip("'")

        if not api_key:
            parser.error(
                "Set GROQ_API_KEY in the .env file."
            )

        if not api_key.startswith("gsk_") or "..." in api_key:

            parser.error(
                "Invalid Groq API key format. "
                "Check your .env file."
            )

        planner = GroqPlanner(api_key, model)

        planner_name = f"Groq cloud LLM: {model}"

        del api_key

    # Ollama LLM mode
    elif provider == "ollama":

        model = args.model or os.getenv(
            "OLLAMA_MODEL",
            "qwen2.5:3b"
        )

        planner = OllamaPlanner(model, args.url)

        planner_name = f"Ollama LLM: {model}"

    # Rule-based offline mode
    else:

        model = None

        planner = OfflinePlanner()

        planner_name = "Rule-based offline (not an LLM)"

    # Get user question
    question = args.question or input(
        "Enter your calculation, conversion "
        "or current-time question: "
    )

    # Initialize output reporter
    reporter = Reporter(
        args.max_steps,
        output=lambda text: print(text, flush=True),
        raw=args.raw
    )

    # Start local HTTP API and ReAct agent
    with start_api() as url:

        reporter.start(
            question,
            planner_name,
            url
        )

        state = Agent(
            planner,
            url,
            args.max_steps,
            reporter
        ).run(question)

    # Display execution summary
    reporter.summary(state)

    # Save text report
    if args.report:

        args.report.write_text(
            "\n".join(reporter.lines) + "\n",
            encoding="utf-8"
        )

    # Save JSON execution history
    if args.trace:

        args.trace.write_text(
            json.dumps(
                {
                    "question": state.question,
                    "task": state.task,
                    "status": state.status,
                    "planner": provider,
                    "model": model,
                    "history": state.history
                },
                indent=2
            ),
            encoding="utf-8"
        )

    return 0 if state.status == "solved" else 1


if __name__ == "__main__":

    try:
        raise SystemExit(main())

    except KeyboardInterrupt:
        print("\nProgram stopped by user.")
        raise SystemExit(130)