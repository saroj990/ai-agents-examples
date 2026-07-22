# Cursor SDK agent demo (Python)

Minimal local agent: create → send a prompt → stream output → print the result.

Uses your **Cursor plan** via `CURSOR_API_KEY` (no separate OpenAI/Anthropic key).

## Requirements

- Python **3.10+** (this machine has `/opt/homebrew/bin/python3.11`)
- A Cursor API key from [Dashboard → Integrations](https://cursor.com/dashboard/integrations)

## Setup

```bash
cd "/Users/saroj/Documents/AI agents"

# Prefer 3.11 — system python3 on macOS may still be 3.9
/opt/homebrew/bin/python3.11 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt

cp .env.example .env
# Edit .env and paste your CURSOR_API_KEY
```

## Run

```bash
source .venv/bin/activate
python agent_demo.py
```

Custom prompt:

```bash
python agent_demo.py "List every file in this folder and say what each one is for."
```

Optional flags:

```bash
python agent_demo.py --model composer-2.5 --cwd .
python agent_demo.py "Your task here"
```

## What the script does

1. Loads `CURSOR_API_KEY` from `.env`
2. Creates a **local** agent against this folder (`cwd`)
3. Sends your prompt
4. Streams assistant text and tool-call status
5. Calls `wait()` for the final status / token usage
6. Closes the agent cleanly (`with` block)

## Research + email agent

`research_and_email.py` searches the web (DuckDuckGo) and emails a list via [Resend](https://resend.com).

Add to `.env` (see `.env.example`):

```bash
RESEND_API_KEY=re_...
RESEND_FROM_EMAIL=onboarding@resend.dev
NOTIFY_EMAIL=you@example.com
```

Then:

```bash
source .venv/bin/activate
pip install -r requirements.txt
python research_and_email.py
```

Custom task:

```bash
python research_and_email.py "Find 5 Python async tutorials and email me the list."
```

## Docs

- [Python SDK](https://cursor.com/docs/sdk/python)
- [Resend docs](https://resend.com/docs)
