"""
Practical Cursor agent: search the web → prepare a list → email it via Resend.

Uses your Cursor plan for reasoning, plus custom tools:
  - search_web  (DuckDuckGo, free)
  - send_email  (Resend API)

Requires in .env:
  CURSOR_API_KEY, RESEND_API_KEY, RESEND_FROM_EMAIL, NOTIFY_EMAIL
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

if sys.version_info < (3, 10):
    print(
        "cursor-sdk requires Python 3.10+. "
        f"You are on {sys.version_info.major}.{sys.version_info.minor}.",
        file=sys.stderr,
    )
    sys.exit(1)

import resend
from ddgs import DDGS
from cursor_sdk import Agent, CursorAgentError, CustomTool, CustomToolContext, LocalAgentOptions

DEFAULT_PROMPT = (
    "Search the web for 5 recent, useful resources about building AI agents. "
    "Prepare a short bullet list (title, one-line summary, URL). "
    "Then email that list to me using the send_email tool. "
    "Do not explore local project files unless needed. "
    "Ignore .venv and .env."
)


def search_web(args: dict, context: CustomToolContext) -> dict:
    """Return a few web search results for the given query."""
    query = str(args.get("query", "")).strip()
    max_results = int(args.get("max_results", 5))
    max_results = max(1, min(max_results, 10))

    if not query:
        return {"error": "query is required"}

    results = []
    with DDGS() as ddgs:
        for item in ddgs.text(query, max_results=max_results):
            results.append(
                {
                    "title": item.get("title", ""),
                    "url": item.get("href", ""),
                    "snippet": item.get("body", ""),
                }
            )

    return {"query": query, "count": len(results), "results": results}


def send_email(args: dict, context: CustomToolContext) -> dict:
    """Send an email through Resend."""
    api_key = os.environ.get("RESEND_API_KEY", "").strip()
    from_email = os.environ.get("RESEND_FROM_EMAIL", "").strip()
    default_to = os.environ.get("NOTIFY_EMAIL", "").strip()

    if not api_key:
        return {"error": "RESEND_API_KEY is not set"}
    if not from_email:
        return {"error": "RESEND_FROM_EMAIL is not set"}

    to = str(args.get("to") or default_to).strip()
    subject = str(args.get("subject", "")).strip()
    body = str(args.get("body", "")).strip()

    if not to:
        return {"error": "to is required (or set NOTIFY_EMAIL in .env)"}
    if not subject:
        return {"error": "subject is required"}
    if not body:
        return {"error": "body is required"}

    resend.api_key = api_key

    # Prefer HTML if body looks like HTML; otherwise send as plain text wrapped in <pre>
    is_html = "<" in body and ">" in body
    payload: dict = {
        "from": from_email,
        "to": [to],
        "subject": subject,
    }
    if is_html:
        payload["html"] = body
    else:
        payload["text"] = body

    try:
        response = resend.Emails.send(payload)
    except Exception as exc:  # noqa: BLE001 — surface Resend errors to the agent
        return {"error": str(exc)}

    email_id = response.get("id") if isinstance(response, dict) else getattr(response, "id", None)
    return {"ok": True, "id": email_id, "to": to, "subject": subject}


def build_custom_tools() -> dict[str, CustomTool]:
    return {
        "search_web": CustomTool(
            description=(
                "Search the public web and return titles, URLs, and snippets. "
                "Use this to gather sources before writing a list."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query, e.g. 'AI agents tutorial 2026'",
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "How many results to return (1-10, default 5)",
                    },
                },
                "required": ["query"],
            },
            execute=search_web,
        ),
        "send_email": CustomTool(
            description=(
                "Send an email via Resend. "
                "Use after you have prepared the final list. "
                "If 'to' is omitted, mail goes to NOTIFY_EMAIL from the environment."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "to": {
                        "type": "string",
                        "description": "Recipient email. Optional if NOTIFY_EMAIL is set.",
                    },
                    "subject": {
                        "type": "string",
                        "description": "Email subject line",
                    },
                    "body": {
                        "type": "string",
                        "description": "Email body (plain text or simple HTML)",
                    },
                },
                "required": ["subject", "body"],
            },
            execute=send_email,
        ),
    }


def require_env(name: str) -> str | None:
    value = os.environ.get(name, "").strip()
    return value or None


def main() -> int:
    load_dotenv()

    parser = argparse.ArgumentParser(
        description="Cursor agent that searches the web and emails a list via Resend",
    )
    parser.add_argument(
        "prompt",
        nargs="?",
        default=DEFAULT_PROMPT,
        help="Task for the agent",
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

    missing = [
        name
        for name in ("CURSOR_API_KEY", "RESEND_API_KEY", "RESEND_FROM_EMAIL", "NOTIFY_EMAIL")
        if not require_env(name)
    ]
    if missing:
        print(
            "Missing required env vars: " + ", ".join(missing) + "\n"
            "Add them to .env (see .env.example), then re-run.",
            file=sys.stderr,
        )
        return 1

    cursor_key = require_env("CURSOR_API_KEY")
    assert cursor_key is not None

    cwd = Path(args.cwd).resolve()
    if not cwd.is_dir():
        print(f"Not a directory: {cwd}", file=sys.stderr)
        return 1

    print(f"cwd:    {cwd}")
    print(f"model:  {args.model}")
    print(f"notify: {require_env('NOTIFY_EMAIL')}")
    print(f"from:   {require_env('RESEND_FROM_EMAIL')}")
    print(f"prompt: {args.prompt}\n")
    print("--- agent output ---\n")

    try:
        with Agent.create(
            api_key=cursor_key,
            model=args.model,
            local=LocalAgentOptions(
                cwd=str(cwd),
                custom_tools=build_custom_tools(),
            ),
        ) as agent:
            print(f"agent_id: {agent.agent_id}\n")

            run = agent.send(args.prompt)
            print(f"run_id:   {run.id}\n")

            for message in run.messages():
                if message.type == "assistant":
                    for block in message.message.content:
                        if block.type == "text":
                            print(block.text, end="", flush=True)
                elif message.type == "tool_call":
                    print(f"\n[tool] {message.name}: {message.status}", flush=True)
                elif message.type == "status":
                    print(f"\n[status] {message.status}", flush=True)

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
        print(
            f"Startup failed: {err.message} (retryable={err.is_retryable})",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
