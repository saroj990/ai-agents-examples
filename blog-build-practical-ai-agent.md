# Build a Practical AI Agent in Python (Search the Web → Email You a List)

*A hands-on guide using the Cursor SDK, custom tools, DuckDuckGo, and Resend — without a separate OpenAI or Anthropic API key.*

---

## What you’ll build

By the end of this guide you’ll have a small Python project that can:

1. Take a goal in plain English (“find 5 AI agent tutorials and email them to me”)
2. **Search the web**
3. **Prepare a short list**
4. **Email that list to you**

You’ll use:

| Piece | Role | Cost |
|--------|------|------|
| **Cursor plan + SDK** | The “brain” — reasons and decides which tools to call | Your Cursor subscription |
| **DuckDuckGo (`ddgs`)** | Web search tool | Free |
| **Resend** | Send email | Free tier available |
| **Your Python tools** | The “hands” — search + email | You write these |

No need to pay OpenAI or Anthropic separately for this path. The agent runs through Cursor.

---

## AI agent vs chatbot (30 seconds)

A **chatbot** mostly returns text.

An **agent** can:

- Decide the next step
- Call **tools** (search, email, APIs, files)
- Read the results
- Loop until the job is done

```text
User goal
   → Agent thinks
   → Calls a tool
   → Sees the result
   → Thinks again
   → Calls another tool (or finishes)
```

That’s the entire mental model. Frameworks and SDKs are wrappers around this loop.

---

## The architecture we’re using

```text
┌─────────────────────────────────────────┐
│  research_and_email.py                  │
│                                         │
│  1. Load secrets from .env              │
│  2. Create a local Cursor agent         │
│  3. Register custom tools:              │
│       • search_web                      │
│       • send_email                      │
│  4. Send a prompt                       │
│  5. Stream tool calls + final answer    │
└─────────────────────────────────────────┘
              │
              ▼
     Cursor agent (your plan)
              │
       ┌──────┴──────┐
       ▼             ▼
  search_web     send_email
  (DuckDuckGo)   (Resend API)
```

**Cursor** decides *when* to search and *when* to email.  
**Your tools** do the real-world work.

---

## What you need before coding

1. **Python 3.10+** (Cursor’s Python SDK requires it; macOS system `python3` is often still 3.9)
2. A **Cursor API key** — [Dashboard → Integrations](https://cursor.com/dashboard/integrations)
3. A **Resend API key** — [resend.com/api-keys](https://resend.com/api-keys)
4. ~20 minutes

Optional but useful: a verified Resend domain later. For day one, Resend’s `onboarding@resend.dev` works and delivers to the email on your Resend account.

---

## Project layout

```text
AI agents/
  agent_demo.py           # Hello-world: agent explores a folder
  research_and_email.py   # Practical agent: search + email
  requirements.txt
  .env.example
  .env                    # your secrets (never commit)
  README.md
```

We’ll focus on the practical agent. Keep `agent_demo.py` as a learning stepping stone.

---

## Step 1 — Create a virtualenv and install packages

```bash
cd "/path/to/AI agents"

# Use 3.10+ explicitly if needed, e.g. Homebrew Python 3.11
python3.11 -m venv .venv
source .venv/bin/activate

pip install cursor-sdk python-dotenv resend ddgs
```

Or from `requirements.txt`:

```bash
pip install -r requirements.txt
```

---

## Step 2 — Configure secrets

Copy the example env file and fill in real values:

```bash
cp .env.example .env
```

Your `.env` should look like:

```bash
# Cursor = agent brain
CURSOR_API_KEY=cursor_...

# Resend = send email
RESEND_API_KEY=re_...

# Sender (use onboarding@resend.dev until you verify a domain)
RESEND_FROM_EMAIL=onboarding@resend.dev

# Where lists should go by default
NOTIFY_EMAIL=you@example.com
```

**Security tip:** Put `.env` in `.gitignore`. Never hardcode keys in Python.

---

## Step 3 — Understand the agent loop in code

The Cursor Python SDK pattern is deliberately small:

```python
from cursor_sdk import Agent, LocalAgentOptions

with Agent.create(
    api_key=os.environ["CURSOR_API_KEY"],
    model="composer-2.5",
    local=LocalAgentOptions(cwd="."),
) as agent:
    run = agent.send("Your task in plain English")
    # stream messages...
    result = run.wait()
```

Three habits that matter in production:

1. **Always use `with`** so the agent is disposed (no leaked processes)
2. **Always call `wait()`** so you know if the run finished, failed, or cancelled
3. **Set `local=` explicitly** so you don’t accidentally assume cloud vs local

That’s your first agent. Next we give it hands.

---

## Step 4 — Add custom tools (the practical part)

Cursor local agents can call **custom Python functions** via `LocalAgentOptions.custom_tools`.

Each tool needs:

- A **name** (`search_web`, `send_email`)
- A clear **description** (the model chooses tools from this)
- An **input schema** (JSON Schema)
- An **`execute`** function

### Tool 1 — Search the web

```python
from ddgs import DDGS
from cursor_sdk import CustomTool, CustomToolContext

def search_web(args: dict, context: CustomToolContext) -> dict:
    query = str(args.get("query", "")).strip()
    max_results = int(args.get("max_results", 5))
    max_results = max(1, min(max_results, 10))

    if not query:
        return {"error": "query is required"}

    results = []
    with DDGS() as ddgs:
        for item in ddgs.text(query, max_results=max_results):
            results.append({
                "title": item.get("title", ""),
                "url": item.get("href", ""),
                "snippet": item.get("body", ""),
            })

    return {"query": query, "count": len(results), "results": results}
```

Return structured data (dicts/lists). The agent reads it on the next turn.

### Tool 2 — Send email with Resend

```python
import resend

def send_email(args: dict, context: CustomToolContext) -> dict:
    resend.api_key = os.environ["RESEND_API_KEY"]
    from_email = os.environ["RESEND_FROM_EMAIL"]
    to = args.get("to") or os.environ["NOTIFY_EMAIL"]
    subject = args["subject"]
    body = args["body"]

    response = resend.Emails.send({
        "from": from_email,
        "to": [to],
        "subject": subject,
        "text": body,
    })

    return {"ok": True, "id": response.get("id"), "to": to}
```

### Register both tools

```python
from cursor_sdk import CustomTool, LocalAgentOptions

custom_tools = {
    "search_web": CustomTool(
        description="Search the public web and return titles, URLs, and snippets.",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "max_results": {"type": "integer"},
            },
            "required": ["query"],
        },
        execute=search_web,
    ),
    "send_email": CustomTool(
        description="Send an email via Resend after the list is ready.",
        input_schema={
            "type": "object",
            "properties": {
                "to": {"type": "string"},
                "subject": {"type": "string"},
                "body": {"type": "string"},
            },
            "required": ["subject", "body"],
        },
        execute=send_email,
    ),
}

with Agent.create(
    api_key=os.environ["CURSOR_API_KEY"],
    model="composer-2.5",
    local=LocalAgentOptions(cwd=".", custom_tools=custom_tools),
) as agent:
    ...
```

**Write tool descriptions carefully.** Vague descriptions → wrong tool use. Sharp descriptions → reliable behavior.

---

## Step 5 — Write a good prompt

Tools alone aren’t enough. Your prompt should state the **outcome** and **constraints**:

```text
Search the web for 5 recent, useful resources about building AI agents.
Prepare a short bullet list (title, one-line summary, URL).
Then email that list to me using the send_email tool.
Do not explore local project files unless needed.
Ignore .venv and .env.
```

Why this works:

- Clear deliverable (5 items + email)
- Explicit tool (`send_email`)
- Guardrails (don’t burn tokens browsing `.venv`)

---

## Step 6 — Run it

```bash
source .venv/bin/activate
python research_and_email.py
```

Or with your own task:

```bash
python research_and_email.py "Find 5 Python asyncio tutorials and email me the list."
```

What you should see in the terminal:

```text
[status] RUNNING
[tool] search_web: running
[tool] search_web: completed
...agent drafts the list...
[tool] send_email: running
[tool] send_email: completed
[status] FINISHED
```

Then check your inbox.

---

## Start smaller if you’re new

Before the email agent, run the hello-world:

```bash
python agent_demo.py "List the files here and explain what this project does."
```

That teaches:

- Auth with `CURSOR_API_KEY`
- Local `cwd`
- Streaming
- Token usage in the result

Then graduate to `research_and_email.py`.

---

## Token usage: what “normal” looks like

Agents use more tokens than a single chat reply because each tool call **adds another turn** of context (system prompt + tool schemas + previous results).

Example from a simple “list the files” run:

```text
tokens: total=61381 (in=37871, out=1014)
```

- **Output ~1k** — the written answer (reasonable)
- **Input higher** — multi-step loop, summed across turns
- **Total includes cache** — not all tokens are brand-new generation

Tips to stay cheaper:

- Tell the agent to ignore `.venv` / huge folders
- Keep prompts narrow
- Prefer few, sharp tools over many vague ones
- Don’t ask the agent to “explore everything”

---

## Common failures and fixes

| Problem | Likely cause | Fix |
|---------|----------------|-----|
| `Missing CURSOR_API_KEY` | Empty `.env` | Paste key; restart shell / reload env |
| `cursor-sdk requires Python 3.10+` | System Python 3.9 | Use `python3.11 -m venv .venv` |
| Email never arrives | Resend from-address rules | Use `onboarding@resend.dev` → your Resend account email, or verify a domain |
| Agent searches files instead of the web | Weak prompt | Say “use search_web” and “don’t explore the repo” |
| Agent doesn’t email | Tool description unclear | Mention `send_email` in the prompt |
| Startup exception | Bad key / network | Catch `CursorAgentError` separately from run `status == "error"` |

Two failure modes to remember:

- **`CursorAgentError`** → run never started (auth, config, network)
- **`result.status == "error"`** → run started, then failed mid-flight

---

## Design principles that actually matter

1. **One clear goal per run** — “research X and email me” beats “be helpful”
2. **Few tools** — 2–5 sharp tools beat 20 vague ones
3. **Return structured tool results** — JSON-like dicts the model can parse
4. **Guardrails** — max results, allowlisted recipients, ignore secrets folders
5. **Observe** — stream tool names/status so you can debug
6. **Dispose** — always `with Agent.create(...)` and `wait()`

---

## Where to go next

Once this works, extend the same pattern:

| Idea | New tool |
|------|----------|
| Daily digest | Schedule the script with cron / GitHub Actions |
| Slack instead of email | `send_slack_message` |
| Save to Notion / Drive | `save_to_notion` |
| Summarize a PDF | `extract_pdf_text` |
| Multi-step research | Keep one agent and call `agent.send()` again for follow-ups |

Same skeleton every time: **Cursor decides → your tool executes → result feeds the next decision.**

---

## Quick reference — commands

```bash
# Setup
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then edit

# Hello world
python agent_demo.py

# Practical agent
python research_and_email.py
python research_and_email.py "Find 5 Rust CLI tutorials and email me."
```

---

## Further reading

- [Cursor Python SDK docs](https://cursor.com/docs/sdk/python)
- [Resend docs](https://resend.com/docs)
- This repo’s `README.md`, `agent_demo.py`, and `research_and_email.py`

---

## Closing thought

You don’t need a giant multi-agent framework to get value. A practical agent is:

> **A model with a goal + a few trustworthy tools + a loop.**

Start with search + email. Once that feels boring, you’re ready for the next tool.
