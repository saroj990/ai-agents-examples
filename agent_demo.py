"""
Minimal Cursor SDK agent demo (local runtime).

Flow: create agent → send a prompt → stream output → wait → exit.
Requires CURSOR_API_KEY and Python 3.10+.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

# cursor-sdk needs Python 3.10+
if sys.version_info < (3, 10):
    print(
        "cursor-sdk requires Python 3.10+. "
        f"You are on {sys.version_info.major}.{sys.version_info.minor}.\n"
        "Try:  /opt/homebrew/bin/python3.11 -m venv .venv",
        file=sys.stderr,
    )
    sys.exit(1)

from cursor_sdk import Agent, CursorAgentError, LocalAgentOptions

DEFAULT_PROMPT = (
    "Look at the files in this folder and summarize what this project is set up to do. "
    "Keep the answer short (3-5 sentences)."
)


def main() -> int:
    load_dotenv()

    parser = argparse.ArgumentParser(description="Run a local Cursor agent demo")
    parser.add_argument(
        "prompt",
        nargs="?",
        default=DEFAULT_PROMPT,
        help="Task for the agent (default: summarize this folder)",
    )
    parser.add_argument(
        "--cwd",
        default=str(Path(__file__).resolve().parent),
        help="Workspace directory for the local agent",
    )
    parser.add_argument(
        "--model",
        default="composer-2.5",
        help="Model id (default: composer-2.5)",
    )
    args = parser.parse_args()

    api_key = os.environ.get("CURSOR_API_KEY", "").strip()
    if not api_key:
        print(
            "Missing CURSOR_API_KEY.\n"
            "1. Create a key at https://cursor.com/dashboard/integrations\n"
            "2. Copy .env.example → .env and paste the key\n"
            "3. Re-run this script",
            file=sys.stderr,
        )
        return 1

    cwd = Path(args.cwd).resolve()
    if not cwd.is_dir():
        print(f"Not a directory: {cwd}", file=sys.stderr)
        return 1

    print(f"cwd:    {cwd}")
    print(f"model:  {args.model}")
    print(f"prompt: {args.prompt}\n")
    print("--- agent output ---\n")

    try:
        with Agent.create(
            api_key=api_key,
            model=args.model,
            local=LocalAgentOptions(cwd=str(cwd)),
        ) as agent:
            print(f"agent_id: {agent.agent_id}\n")

            run = agent.send(args.prompt)
            print(f"run_id:   {run.id}\n")

            # Stream live messages (tool calls + assistant text)
            for message in run.messages():
                if message.type == "assistant":
                    for block in message.message.content:
                        if block.type == "text":
                            print(block.text, end="", flush=True)
                elif message.type == "tool_call":
                    print(f"\n[tool] {message.name}: {message.status}", flush=True)
                elif message.type == "status":
                    print(f"\n[status] {message.status}", flush=True)

            # Always wait() so you get a terminal result and clean shutdown
            result = run.wait()

            print("\n\n--- result ---")
            print(f"status: {result.status}")
            if result.usage is not None:
                print(
                    f"tokens: total={result.usage.total_tokens} "
                    f"(in={result.usage.input_tokens}, out={result.usage.output_tokens})"
                )

            if result.status == "error":
                print("Run started but failed. Check the transcript above.", file=sys.stderr)
                return 2

            if result.result:
                print("\nfinal text:")
                print(result.result)

            return 0

    except CursorAgentError as err:
        # Auth / config / network — the run never started
        print(
            f"Startup failed: {err.message} (retryable={err.is_retryable})",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
