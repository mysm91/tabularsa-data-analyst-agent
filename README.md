# Tabularsa Data Analyst Agent

An AI **data-analyst chat agent**: ask business questions in plain language (English or Persian) and get back **real answers from a live database**, with the **exact SQL shown**, inline **charts**, **cohort-retention heatmaps**, and one-command **Metabase dashboard** generation.

Built with [pydantic-ai](https://ai.pydantic.dev/) as a single agent with specialized tools, plus RAG over table documentation so the model understands your schema's *business meaning*, not just its columns.

> Configured out of the box for **Tabularsa**, a simulated video-on-demand (VOD) dataset used in a data-analysis bootcamp (a Pagila-style PostgreSQL schema). It is straightforward to point at **your own** database — see [Adapting to your dataset](#adapting-to-your-own-dataset).

![Cohort retention heatmap](docs/sample-cohort-retention.png)

*The agent generating a cohort-retention heatmap (Persian labels rendered correctly).*

---

## Table of contents

- [What it can do](#what-it-can-do)
- [Getting started, step by step](#getting-started-step-by-step) ← **start here if you're not a developer**
- [How to use it](#how-to-use-it)
- [How it works](#how-it-works)
- [Tech stack](#tech-stack)
- [Configuration reference](#configuration-reference)
- [Project structure](#project-structure)
- [Adapting to your own dataset](#adapting-to-your-own-dataset)
- [Design decisions & lessons learned](#design-decisions--lessons-learned)
- [Troubleshooting](#troubleshooting)
- [Tests](#tests)
- [Acknowledgments](#acknowledgments)
- [License](#license)

---

## What it can do

- **Answer data questions with live SQL.** Natural language → a read-only `SELECT` → a concise answer. The agent **always shows the final query it used** in a `sql` block, so every number is auditable.
- **Draw charts inline.** Bar / line / pie rendered server-side (matplotlib) and shown directly in the chat. **Persian-aware**: Arabic-script labels are correctly shaped and right-to-left.
- **Cohort-retention heatmaps.** A dedicated tool computes a first-purchase-month × months-since retention grid and renders it as an annotated heatmap. Auto-excludes the incomplete trailing month so you never see a fake "cliff".
- **Build real Metabase dashboards.** From one request, it creates native-SQL question cards and assembles them into a dashboard in your personal collection — including true **funnel** visualizations and readable **row** charts. It can also **append** cards to an existing dashboard instead of duplicating it.
- **Search table documentation (RAG).** Schema and business-meaning questions are answered from Markdown docs in `table-docs/`, embedded into an in-memory vector store. You enrich these docs over time and the agent gets smarter.
- **Bilingual & RTL-correct UI.** The chat interface renders mixed Persian/English text in the correct direction.
- **Safety by construction.** Read-only `SELECT`-only queries; the agent is **pinned to a single schema** and cannot read others; dashboard card SQL is validated against the database *before* anything is created.

---

## Getting started, step by step

**No programming experience needed.** This walks you through everything. It takes about 15 minutes, most of which is one download. Commands are meant to be copy-pasted exactly. (Instructions are for **macOS**; notes for Windows/Linux are included where they differ.)

### What you'll need (three things)

1. **This project** (you'll download it in Step 2).
2. **An AI API key** — a password-like string that lets the app use an AI model. You get it from an AI provider (see Step 4).
3. **Database login details** — host, database name, username, password for the PostgreSQL database you want to ask questions about. *(In the bootcamp, the course staff provide these. Otherwise, they come from whoever runs your database.)*

> *(Optional)* For the "build a dashboard" feature you also need a **Metabase** login. You can skip it and everything else still works.

### Step 1 — Install the two tools the app needs

You need **uv** (runs the app and handles Python for you) and **git** (downloads the code).

Open the **Terminal** app first:
- **macOS:** press `Cmd + Space`, type `Terminal`, press Enter.
- **Windows:** open `PowerShell` from the Start menu.
- **Linux:** open your terminal app.

Then install **uv** by pasting this and pressing Enter:

```bash
# macOS / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
```
```powershell
# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

**git** is already on most Macs (if not, typing `git` will prompt you to install it). On Windows, get it from [git-scm.com](https://git-scm.com/download/win).

> After installing uv, **close and reopen the Terminal** so it picks up the new command.

### Step 2 — Download the project

Paste this (it downloads the code into a folder named `tabularsa-data-analyst-agent` and moves into it):

```bash
git clone https://github.com/mysm91/tabularsa-data-analyst-agent.git
cd tabularsa-data-analyst-agent
```

*(Prefer not to use git? On the GitHub page click the green **Code** button → **Download ZIP**, unzip it, then in Terminal type `cd ` and drag the unzipped folder onto the Terminal window and press Enter.)*

### Step 3 — Install the app

```bash
uv sync
```

This creates a private environment and installs everything. The **first run also downloads a small AI text-embedding model (~80 MB)**, so give it a minute. You only do this once.

### Step 4 — Get your AI API key

The app works with any "OpenAI-compatible" provider. Pick one:

- **OpenAI** (simplest): create a key at [platform.openai.com/api-keys](https://platform.openai.com/api-keys). Your base URL is `https://api.openai.com/v1`.
- **A regional aggregator** (e.g. if OpenAI isn't directly usable from your region): services like GapGPT or AvalAI give you an OpenAI-compatible key and a base URL such as `https://api.avalai.ir/v1`. Use the key and base URL from their dashboard.

Keep this key handy for the next step. **Treat it like a password.**

### Step 5 — Create your settings file

The project includes a template called `.env.example`. Copy it to a real settings file named `.env`:

```bash
cp .env.example .env
```
*(Windows PowerShell: `copy .env.example .env`)*

Now **open `.env` in a text editor** to fill it in. The simplest way on macOS:

```bash
open -e .env
```
*(Or open the file in any editor — TextEdit, VS Code, Notepad. It's just a text file.)*

Fill in these lines (everything after `=`, no quotes needed). Here's what each means in plain words:

```bash
# The AI provider key and address from Step 4
OPENAI_API_KEY=paste-your-key-here
OPENAI_BASE_URL=https://api.openai.com/v1        # or your aggregator's URL
MODEL_NAME=gpt-5-nano                            # a small, cheap, capable model

# Your database login details
DB_HOST=the-database-server-address
DB_PORT=5432                                     # usually 5432 for PostgreSQL
DB_NAME=the-database-name
DB_USER=your-username
DB_PASSWORD=your-password
DB_SCHEMA=public                                 # for the Tabularsa dataset, use: vod

# Leave the Metabase lines blank unless you want the dashboard feature
```

Save the file and close the editor. **This file stays on your computer and is never shared** (it's automatically excluded from git).

> Tip: use a **read-only** database user if you can. The app only ever runs read queries, but a read-only user makes that guaranteed.

### Step 6 — Start it

```bash
uv run python main.py
```

Wait a few seconds until you see a line like `Loaded N document sections` and `Uvicorn running on http://0.0.0.0:8000`.

### Step 7 — Open it in your browser

Go to **http://localhost:8000**

You'll see a chat box. Type a question (see [How to use it](#how-to-use-it) below) and press Enter. That's it. 🎉

### Step 8 — Stopping and restarting

- **To stop the app:** click the Terminal window and press **`Ctrl + \`** (Control and backslash). *Avoid `Ctrl + C`* here — it can leave the address "busy".
- **To start it again later:** open Terminal, then:
  ```bash
  cd tabularsa-data-analyst-agent
  uv run python main.py
  ```
- **If it says the address is already in use:** something is still running on it. Free it with:
  ```bash
  kill -9 $(lsof -t -i:8000)
  ```

Stuck? See [Troubleshooting](#troubleshooting).

---

## How to use it

Just chat. English and Persian both work. Try these — each shows what you'll get back:

| Type this | What you get |
|---|---|
| `What tables are available?` | A list of the tables the agent can read. |
| `What percentage of payments failed?` | The number, **plus the exact SQL** it ran (so you can trust it). |
| `Draw a line chart of successful payments per month` | A chart appears right in the chat. |
| `یک نمودار میله‌ای از ۱۰ فیلم پرفروش بکش` | A bar chart with correct Persian labels. |
| `Show a cohort retention heatmap` | The retention grid (like the image at the top). |
| `Top 30 films by clicks` | A horizontal chart where **every** label is readable. |
| `Build a Metabase dashboard with a full conversion funnel` | Creates real cards + a funnel and gives you a **clickable dashboard link**. |
| `Add a daily-revenue card to dashboard 42` | Adds to an existing dashboard instead of making a duplicate. |

A few good habits:
- **Be specific about time and definitions** ("successful payments in 2026", "active = bought at least once"). The agent states the definition it used.
- **Every data answer includes the SQL** under "Query used:". If a number looks surprising, read the query.
- **Switch models** with the dropdown in the UI (cheapest is selected by default).
- The agent **tells you when something failed** rather than pretending it worked — if a dashboard card can't be built, it says why.

---

## How it works

```
                ┌─────────────────────────────────────────────┐
   You  ──────► │   pydantic-ai Agent  (one model, many tools) │
 (chat UI)      └─────────────────────────────────────────────┘
                       │          │            │            │
            ┌──────────┘   ┌──────┘     ┌──────┘      ┌──────┘
            ▼              ▼            ▼             ▼
     query_database   search_     create_chart   create_metabase_
     list_tables      table_docs  cohort_        dashboard
            │          (RAG)      retention      list_metabase_dashboards
            ▼              ▼            ▼             ▼
       PostgreSQL     ChromaDB     matplotlib     Metabase REST API
       (read-only,    (table-docs   PNG → /charts  (native SQL cards
        one schema)    *.md)         static mount   + dashboards)
```

**Tool routing.** The model picks tools based on intent: documentation search for "what/structure" questions, SQL for "how many/which", charts/heatmaps/dashboards when a visual is requested, and combinations for complex asks.

**RAG over table docs.** On startup, every `table-docs/*.md` file is split on Markdown headers and embedded into an in-memory ChromaDB collection (local MiniLM embeddings — no external embedding calls). Because retrieval returns *fragments*, the most important facts about a table are written into its **first paragraph** so they always surface.

**The documentation-enrichment loop** (the core idea): the agent can query the database to explore a table, you turn what it finds into a `table-docs/<table>.md` file, restart, and the agent permanently understands that table better. Good documentation is what separates correct analysis from confident-but-wrong analysis.

**Charts** are generated server-side and written to `_charts/`, served by a static mount at `/charts/`. The chart tools run their SQL themselves, so the data never has to pass through the language model (which means it can't be mis-transcribed).

## Tech stack

| Layer | Choice |
|---|---|
| Agent framework | [pydantic-ai](https://ai.pydantic.dev/) (`OpenAIResponsesModel`, `agent.to_web()`) |
| LLM | Any OpenAI-compatible endpoint (OpenAI, or an aggregator like GapGPT / AvalAI / OpenRouter) |
| Database | PostgreSQL (`psycopg2`), read-only user recommended |
| RAG | ChromaDB (in-memory) with local `all-MiniLM-L6-v2` embeddings |
| Charts | matplotlib (+ `arabic-reshaper` / `python-bidi` for older matplotlib), bundled Vazirmatn font |
| Dashboards | Metabase REST API (v0.48+) |
| Web | FastAPI / Starlette via pydantic-ai, served by uvicorn |
| Tooling | [uv](https://docs.astral.sh/uv/) (Python ≥ 3.13) |

## Configuration reference

All configuration is via environment variables (loaded from `.env`). See [`.env.example`](.env.example) for the full list.

| Variable | Required | Description |
|---|---|---|
| `OPENAI_API_KEY` | ✅ | Key for your LLM endpoint. |
| `OPENAI_BASE_URL` | ✅ | LLM base URL. `https://api.openai.com/v1`, or an aggregator's URL. |
| `MODEL_NAME` | – | Default model id (default `gpt-5-nano`). Any model your endpoint serves. |
| `DB_HOST` `DB_PORT` `DB_NAME` `DB_USER` `DB_PASSWORD` | ✅ | PostgreSQL connection. |
| `DB_SCHEMA` | – | The **only** schema exposed to the agent (default `public`). Unqualified table names resolve here. |
| `APP_HOST` `APP_PORT` | – | Web server bind (default `0.0.0.0:8000`). |
| `METABASE_URL` `METABASE_USERNAME` `METABASE_PASSWORD` | – | Only for the dashboard feature. Leave blank to disable. |
| `METABASE_PROXY` | – | `none` (direct, default) or a proxy URL if your Metabase host needs one. |
| `METABASE_DATABASE_ID` | – | Optional: pin the Metabase database id used for card SQL. |

> **Never commit `.env`.** It is gitignored. Use a **read-only** database user — the app blocks non-`SELECT` queries in code, but defense in depth at the DB level is strongly recommended.

The UI's model picker is configured in `agent.py` → `WEB_MODELS`.

## Project structure

```
.
├── agent.py            # The agent: system prompt + all @agent.tool definitions
├── main.py             # Entry point (uvicorn)
├── config.py           # Env-driven configuration (no hard-coded secrets/hosts)
├── db_utils.py         # PostgreSQL connection; schema pinned to DB_SCHEMA
├── doc_search.py       # RAG over table-docs (ChromaDB, in-memory)
├── doc_generator.py    # Generate baseline table docs from information_schema
├── utils.py            # Helpers (SQL validation, formatting)
├── ui_custom.html      # Stock chat UI + a small bidi/RTL CSS patch
├── table-docs/         # Markdown docs = the RAG knowledge base (edit these!)
├── metabase/           # Vendored Metabase REST client + dashboard builder
│   ├── metabase_client.py
│   └── dashboards.py
├── assets/fonts/       # Vazirmatn (OFL) — Persian-capable chart font
├── tests/              # Pytest suite (integration tests need a live DB)
├── .env.example        # Copy to .env and fill in
└── pyproject.toml
```

## Adapting to your own dataset

This repo ships configured for the Tabularsa VOD schema, but it is a general template:

1. **Point at your DB** in `.env` and set `DB_SCHEMA` to your schema.
2. **Rewrite the system prompt** in `agent.py` (`INSTRUCTIONS`): describe your business, your key tables, and any metric definitions (e.g. how *you* define "active user" or "revenue"). The metric-definitions section is what keeps answers consistent.
3. **Generate baseline docs**, then enrich them:
   ```bash
   uv run python doc_generator.py --all       # one .md per table
   ```
   Edit each `table-docs/<table>.md` to add business meaning and put the **critical facts in the first paragraph**.
4. **Keep or drop** the domain-specific tools. `cohort_retention` assumes a `payments`-like table; adjust its SQL or remove it. `create_chart`, `query_database`, and the Metabase tools are domain-agnostic.

## Design decisions & lessons learned

These are the non-obvious choices, each driven by a real failure encountered while building it:

- **The agent is pinned to one schema** (`search_path` + `information_schema` filters). Beyond safety, it prevents the model from wandering into lookalike tables in other schemas.
- **Critical facts live in the first paragraph of each doc.** RAG retrieves fragments, not whole files — a fact buried three sections down never gets retrieved. (Symptom that taught this: the agent found the right table but used a wrong-cased status literal that silently returned zero rows.)
- **Charts run their own SQL.** Passing query results *through* the LLM invites transcription errors; the chart tools fetch and plot server-side.
- **Cohort/monthly analyses exclude the incomplete trailing month.** The first cohort heatmap showed a dramatic "churn cliff" that was simply the latest month being a few days old.
- **Per-entity funnels must respect the event model.** In this dataset, top-of-funnel "visit" events are not tied to an entity; naively joining them silently drops rows and inflates conversion. Encoding that fact in the table docs is what fixed it.
- **Dashboard cards are validated before creation.** Every card's SQL is executed against the DB first; if it errors or returns zero rows, the tool refuses rather than shipping a broken tile.
- **Metabase has no "heatmap" display** — matrix data becomes a pivoted **table** card; the heatmap image is for the chat.
- **Tool results carry guardrail warnings.** E.g. querying a success-only *view* for failure analysis returns a warning in the tool result, because models read tool results even when they skim instructions.
- **Persian in matplotlib is version-dependent.** matplotlib ≥ 3.11 shapes/orders RTL natively; older versions need `arabic-reshaper` + `python-bidi`. The code detects the version and does the right thing (applying both on ≥ 3.11 would double-reverse the text).

## Troubleshooting

- **Chat replies with an LLM/connection error** → your LLM endpoint is unreachable. Check it directly: `curl -m 8 $OPENAI_BASE_URL/models`. If you're on a restricted network and a hostname won't resolve, switching your DNS to `1.1.1.1` / `8.8.8.8`, or using a regional OpenAI-compatible aggregator, usually fixes it.
- **`Address already in use` on port 8000** → `kill -9 $(lsof -t -i:8000)` (you used `Ctrl + C` instead of `Ctrl + \`).
- **Edited a `table-docs/*.md` but the agent doesn't see it** → the vector store is built at startup; restart the server (or call `doc_searcher.refresh_documents()`).
- **Persian chart text looks reversed/disconnected** → ensure `assets/fonts/Vazirmatn-Regular.ttf` is present; it's required for Arabic-script shaping.
- **Metabase calls fail** → confirm `METABASE_URL`/credentials, and whether your host needs `METABASE_PROXY`. Dashboard card SQL must **schema-qualify** tables (e.g. `myschema.payments`) because Metabase defaults to `public`, unlike the agent's pinned connection.
- **Chat UI fails to load after upgrading `pydantic-ai`** → [`ui_custom.html`](ui_custom.html) is a copy of the stock chat UI with a small bidi/RTL CSS patch, and it references the chat-UI asset bundle by version. After a major `pydantic-ai` upgrade, re-capture it (fetch `/` from a vanilla `agent.to_web()` run and re-apply the `<style>` block), or delete it to fall back to the default UI (you lose only the RTL CSS).

## Tests

```bash
uv run pytest tests/ -v
```

`test_utils.py` runs without a database. The other tests are **integration tests** that connect to the configured database, so they need a valid `.env` (and will fail without one — that's expected).

## Acknowledgments

The original teaching project — the base agent, the table-docs scaffold, and the Tabularsa dataset — was created by **Hesam Zamanpour** for the **Rahnema College** data-analysis bootcamp. This repository is a substantially extended version (charts, Persian/RTL support, cohort analytics, Metabase dashboard generation, schema safety, SQL transparency, and the documentation-enrichment workflow), published with permission. Thanks to Hesam and the Rahnema College team.

Fonts: [Vazirmatn](https://github.com/rastikerdar/vazirmatn) by Saber Rastikerdar (SIL Open Font License).

## License

[MIT](LICENSE) © 2026 Meysam Shahrashoub
