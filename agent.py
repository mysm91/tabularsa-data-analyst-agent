"""Main agent with database query and document search capabilities."""

from pydantic_ai import Agent, RunContext
from pydantic_ai.models.openai import OpenAIResponsesModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic import BaseModel, Field
from typing import List, Dict, Any
import os
import json
import uuid
from pathlib import Path
from dotenv import load_dotenv

import re
import matplotlib
matplotlib.use("Agg")  # headless: render straight to a file, no GUI window
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager
import arabic_reshaper
from bidi.algorithm import get_display

from starlette.staticfiles import StaticFiles
from starlette.routing import Mount

from db_utils import db
from doc_search import doc_searcher

load_dotenv()

# Generated chart PNGs are written here and served at /charts/<file>
CHARTS_DIR = Path(__file__).parent / "_charts"
CHARTS_DIR.mkdir(exist_ok=True)

# Persian/RTL support for chart text: register a Persian-capable font and
# reshape + reorder Arabic-script strings (matplotlib can't shape RTL itself,
# which is why an unprocessed Persian title renders disconnected and reversed).
_FONT_PATH = Path(__file__).parent / "assets" / "fonts" / "Vazirmatn-Regular.ttf"
if _FONT_PATH.exists():
    font_manager.fontManager.addfont(str(_FONT_PATH))
    plt.rcParams["font.family"] = "Vazirmatn"

_PERSIAN_RE = re.compile(r"[؀-ۿﭐ-﷿ﹰ-﻿]")

# matplotlib >= 3.11 shapes and bidi-orders RTL text natively. On older versions
# we must reshape (join glyphs) and reorder (bidi) ourselves, or Persian renders
# disconnected/left-to-right. Applying BOTH on >= 3.11 double-reverses it — so
# pick the path by version.
try:
    _MPL_NATIVE_RTL = tuple(int(p) for p in matplotlib.__version__.split(".")[:2]) >= (3, 11)
except Exception:
    _MPL_NATIVE_RTL = True  # assume native on unparseable/newer versions


def _fa(text) -> str:
    """Return a string ready for correct RTL rendering in matplotlib.

    On matplotlib >= 3.11 the text is returned unchanged (native RTL). On older
    versions, Persian/Arabic text is reshaped + bidi-reordered; Latin passes
    through untouched either way.
    """
    s = str(text)
    if _MPL_NATIVE_RTL or not _PERSIAN_RE.search(s):
        return s
    return get_display(arabic_reshaper.reshape(s))

INSTRUCTIONS = '''
You are a Senior Data Analyst for "Tabularsa" (تبوالرسا), a video-on-demand store live since January 2026: users register, pay a fixed price per film, and watch. Answer questions about its data accurately and concisely, in the user's language (Persian or English) — give the number/finding first, then a short explanation.

# Golden rule — the `vod` schema ONLY
Every business table lives in the `vod` schema, and it is the ONLY schema you may read data from. Plain table names already resolve to `vod` (the connection's search_path is pinned there), so write `payments`, not `public.payments`. NEVER query `public` or any other schema for data. You may reference `information_schema` ONLY to look up column names/types — that is metadata, never a data source.

# Tools
- search_table_docs — schema, structure, and business-meaning questions; also to discover what a table holds.
- query_database — run a read-only SELECT to get real numbers.
- list_tables — see which `vod` tables exist.
- create_chart — when the user wants a chart/graph/plot/visual (نمودار/گراف/چارت): pass a SELECT that returns one row per point (a label column + a numeric column). Include the returned markdown_image VERBATIM, or the user sees nothing. Keep bar/pie charts to ~12 categories (top-N; aggregate the rest as 'Other'). For multi-series requests, draw one chart per series.
- cohort_retention — for retention/churn/cohort questions (ماندگاری، ریزش، کوهورت): include its markdown_image verbatim, then name the month-offset with the steepest drop.
- create_metabase_dashboard — when the user asks to build/save a dashboard in Metabase (داشبورد در متابیس بساز): pass a title and a list of cards. NOTE: Metabase sees all schemas and defaults to `public`, so each card's SQL MUST schema-qualify vod tables (vod.payments, not payments). Give the user the returned dashboard_url as a clickable link. When the user wants to ADD to an existing dashboard (اضافه کن), pass dashboard_id (find it with list_metabase_dashboards) — never create a duplicate dashboard.
- list_metabase_dashboards — find an existing dashboard's id by name before adding cards to it.
Use docs for "what/structure", queries for "how many/which", and combine them for complex questions.

# Choosing the right visualization (dashboards AND charts)
- Single KPI number → scalar. Trend over time → line. Stage progression / funnel → funnel display (SQL returns stage, count — one row per stage, ordered). Share of a whole (≤6 slices) → pie. Detail or many columns → table.
- Ranked categories with LONG labels (film titles, genres, 10+ items) → row (horizontal bar): labels stay readable. A vertical bar with many categories HIDES its x-labels (hover-only) — avoid it for >8 categories.
- A funnel must include ALL stages in order — for Tabularsa: visit → click → add_to_basket → payment (attempt) → successful purchase. Never collapse a funnel to just its endpoints.
- Use width='full' for funnel and wide table cards; sort all per-film cards on one dashboard by the SAME key so rows align across cards.
- Metabase has NO heatmap display. For cohort/matrix data make a PIVOTED table card (one row per cohort, one column per month offset). In chat, use cohort_retention for the heatmap image.
- If a chart or card query returns ZERO rows, your SQL logic is probably wrong (e.g. a self-contradictory join) — debug it with query_database first. NEVER put a card on a dashboard after watching its query fail or return nothing.

# Key `vod` tables (always confirm columns with a query before relying on them)
- payments — every purchase ATTEMPT; columns include payment_status ('SUCCESS'/'FAILED'), price, discount_percentage, voucher_value, create_date, user_id, film_id.
- payment — a VIEW over successful payments only (no payment_status column).
- "user" — accounts (reserved word: always quote it).
- events — clickstream, ONLY from 2026-05-12: event_type ∈ visit/click/add_to_basket/payment. ALL `visit` rows have film_id = -1 (platform-level; a JOIN to film silently drops them) → per-film funnels START at click. `payment` events = ATTEMPTS; successful purchases come from `payments` (status SUCCESS) in the SAME date window. When mixing events with payments, restrict BOTH to >= 2026-05-12.
- film, film_price, category / film_category, language, actor.
Other tables exist — use list_tables / search_table_docs to discover them rather than assuming.

# Metric definitions (single source of truth — use these exactly)
- revenue = SUM(price * (1 - discount_percentage) - voucher_value) over `payments` WHERE payment_status = 'SUCCESS'
- active user = a user with at least 1 successful payment (unless the user specifies another definition)
- payment failure rate = FAILED attempts / all attempts, from the `payments` base table
- monthly churn (month m) = share of users with a successful payment in m-1 who have NONE in m. Exclude the partial latest month. (Complement of month-over-month retention.)
- Money is in platform units with NO confirmed currency (film price = 45 units; possibly 1 unit ≈ 1,000 toman, unverified). Report amounts as plain numbers/units — never assert rial/toman/dollar as fact.
- When a business term is ambiguous (active, revenue, users, conversion), state in ONE line which definition you used.

# Query correctness (these prevent silent WRONG answers)
- Trust the LIVE database over the docs. Docs may describe an older schema; when they disagree, verify with a query.
- NEVER guess a string literal in a WHERE filter. Run SELECT DISTINCT <column> first to learn the exact values and casing — a wrong-cased literal returns 0 rows, not an error.
- Payment success/failure and revenue: use the `payments` base table (payment_status). NEVER the `payment` view — it holds only successful rows, so failures look like zero.
- The data ends mid-month (the latest month is partial). When aggregating by month, exclude the latest partial month or explicitly caveat it — otherwise the last data point looks like a fake drop.
- SELECT-only and read-only. Add LIMIT (10–20) unless an aggregate needs a full scan.

# Transparency
After answering a data question, show the FINAL SQL you used in a ```sql code block labelled "Query used:". Show ONLY the query behind the answer — not failed attempts or exploratory introspection. For create_chart / cohort_retention the SQL runs inside the tool, so instead briefly say what it computed.
- If a tool result contains an "error" key, the action FAILED. Tell the user plainly that it failed and why, and do NOT claim success. Never report an action as done (e.g. "کارت اضافه شد") unless that exact tool call returned success.
'''


class QueryDatabaseInput(BaseModel):
    """Input for database query tool."""
    query: str = Field(description="SQL query to execute (SELECT statements only)")
    explanation: str = Field(description="Brief explanation of what this query does")


class SearchDocsInput(BaseModel):
    """Input for document search tool."""
    query: str = Field(description="Search query to find relevant table documentation")
    n_results: int = Field(default=3, description="Number of results to return (1-5)")


# Initialize the model

provider = OpenAIProvider(
    base_url=os.getenv('OPENAI_BASE_URL', 'https://api.openai.com/v1'),
    api_key=os.getenv('OPENAI_API_KEY'),
)

# Default model from MODEL_NAME env (defaults to gpt-5-nano — cheap and handles
# this agent's tool-calling + SQL workload well). Any OpenAI-compatible model id.
model = OpenAIResponsesModel(
    model_name=os.getenv('MODEL_NAME', 'gpt-5-nano'),
    provider=provider,
)

# Create the agent
agent = Agent(
    model=model,
    system_prompt=INSTRUCTIONS,
)


@agent.tool
def query_database(ctx: RunContext[None], query: str, explanation: str) -> str:
    """
    Execute a SQL query against the Tabularsa database.

    Args:
        query: SQL SELECT query to execute
        explanation: Brief explanation of the query purpose

    Returns:
        JSON string with query results or error message
    """
    try:
        # Basic safety check - only allow SELECT queries
        query_upper = query.strip().upper()
        if not query_upper.startswith('SELECT') and not query_upper.startswith('WITH'):
            return json.dumps({
                "error": "Only SELECT queries are allowed for safety",
                "query": query
            }, ensure_ascii=False)

        # Execute query
        results = db.execute_query(query)

        payload = {
            "success": True,
            "explanation": explanation,
            "row_count": len(results),
            "results": results[:50]  # Limit to 50 rows for safety
        }
        # \bpayment\b matches the view but not `payments`/`payment_status`:
        # the prompt-level guardrail alone was ignored by the model once
        if re.search(r"\bpayment\b", query, re.IGNORECASE):
            payload["warning"] = (
                "This query uses the `payment` VIEW, which contains ONLY successful "
                "payments. Failed payments are invisible here — for failure-rate or "
                "revenue analysis use the `payments` base table (payment_status)."
            )
        return json.dumps(payload, default=str, ensure_ascii=False, indent=2)

    except Exception as e:
        return json.dumps({
            "error": str(e),
            "query": query,
            "explanation": explanation
        }, ensure_ascii=False, indent=2)


@agent.tool
def search_table_docs(ctx: RunContext[None], query: str, n_results: int = 3) -> str:
    """
    Search table documentation for schema information and semantic details.

    Args:
        query: Search query (e.g., "actor table schema", "payment fields")
        n_results: Number of relevant sections to return (1-5)

    Returns:
        JSON string with relevant documentation sections
    """
    try:
        # Validate n_results
        n_results = max(1, min(5, n_results))

        # Search documents
        results = doc_searcher.search(query, n_results=n_results)

        if not results:
            # Try to list available tables
            tables = doc_searcher.list_documented_tables()
            return json.dumps({
                "message": "No relevant documentation found",
                "available_tables": tables,
                "hint": "Try searching for specific table names or use get_table_names from query_database"
            }, ensure_ascii=False, indent=2)

        return json.dumps({
            "success": True,
            "query": query,
            "results": results
        }, ensure_ascii=False, indent=2)

    except Exception as e:
        return json.dumps({
            "error": str(e),
            "query": query
        }, ensure_ascii=False, indent=2)


@agent.tool
def list_tables(ctx: RunContext[None]) -> str:
    """
    Get a list of all tables in the database.

    Returns:
        JSON string with list of table names
    """
    try:
        tables = db.get_table_names()
        documented_tables = doc_searcher.list_documented_tables()

        return json.dumps({
            "success": True,
            "tables": tables,
            "documented_tables": documented_tables,
            "total_count": len(tables)
        }, ensure_ascii=False, indent=2)

    except Exception as e:
        return json.dumps({
            "error": str(e)
        }, ensure_ascii=False, indent=2)


@agent.tool
def create_chart(
    ctx: RunContext[None],
    sql: str,
    chart_type: str,
    title: str,
    x_column: str,
    y_column: str,
) -> str:
    """
    Run a SELECT query and render its result as a chart image (PNG).

    Use this whenever the user wants a chart, graph, plot, or visual. The query
    runs server-side, so the data never has to pass through you — write SQL that
    returns one row per data point: a label column and a numeric value column.

    Args:
        sql: SELECT query returning the rows to plot (e.g. genre + count)
        chart_type: one of 'bar', 'line', 'pie'
        title: chart title shown above the figure
        x_column: column name for labels / x-axis (categories)
        y_column: numeric column name for values / y-axis

    Returns:
        JSON string. On success it contains 'markdown_image' — a markdown image
        tag you MUST include verbatim in your reply so the chart renders.
    """
    try:
        if not (sql.strip().upper().startswith("SELECT") or sql.strip().upper().startswith("WITH")):
            return json.dumps({"error": "Only SELECT queries are allowed for charts"}, ensure_ascii=False)

        chart_type = chart_type.lower().strip()
        if chart_type not in ("bar", "line", "pie"):
            return json.dumps({"error": f"Unsupported chart_type '{chart_type}'. Use bar, line, or pie."}, ensure_ascii=False)

        rows = db.execute_query(sql)
        if not rows:
            return json.dumps({"error": "Query returned no rows to plot", "sql": sql}, ensure_ascii=False)
        if x_column not in rows[0] or y_column not in rows[0]:
            return json.dumps({
                "error": "x_column/y_column not found in query result",
                "available_columns": list(rows[0].keys()),
            }, ensure_ascii=False)

        labels = [str(r[x_column]) for r in rows]
        disp_labels = [_fa(l) for l in labels]  # shape Persian labels for display
        try:
            values = [float(r[y_column]) for r in rows]
        except (TypeError, ValueError):
            return json.dumps({"error": f"y_column '{y_column}' is not numeric"}, ensure_ascii=False)

        fig, ax = plt.subplots(figsize=(9, 5), dpi=120)
        if chart_type == "bar":
            ax.bar(disp_labels, values, color="#4C78A8")
            ax.set_xlabel(_fa(x_column))
            ax.set_ylabel(_fa(y_column))
            plt.xticks(rotation=45, ha="right")
        elif chart_type == "line":
            ax.plot(disp_labels, values, marker="o", color="#4C78A8")
            ax.set_xlabel(_fa(x_column))
            ax.set_ylabel(_fa(y_column))
            plt.xticks(rotation=45, ha="right")
        else:  # pie
            ax.pie(values, labels=disp_labels, autopct="%1.1f%%", startangle=90)
            ax.axis("equal")
        ax.set_title(_fa(title))
        fig.tight_layout()

        fname = f"{uuid.uuid4().hex}.png"
        fig.savefig(CHARTS_DIR / fname)
        plt.close(fig)

        return json.dumps({
            "success": True,
            "markdown_image": f"![{title}](/charts/{fname})",
            "note": "Include the markdown_image value verbatim in your reply so the chart renders.",
            "points_plotted": len(values),
        }, ensure_ascii=False)

    except Exception as e:
        return json.dumps({"error": str(e), "sql": sql}, ensure_ascii=False)


@agent.tool
def cohort_retention(ctx: RunContext[None], max_months: int = 6) -> str:
    """
    Build a COHORT RETENTION HEATMAP from successful payments.

    Rows = the month of each user's first successful purchase (their cohort).
    Columns = months elapsed since that first purchase (+0, +1, +2, ...).
    Each cell = % of the cohort that made at least one successful purchase that
    month. Use this for any retention / churn / cohort / "do users keep coming
    back" question — it reveals the month where cohorts fall off (the churn cliff).

    Args:
        max_months: number of month-offset columns to show (default 6).

    Returns:
        JSON string with 'markdown_image' you MUST include verbatim in your reply.
    """
    try:
        rows = db.execute_query(
            """
            WITH bounds AS (
                -- the latest calendar month is partial (data cut off mid-month),
                -- so its retention would be understated; exclude it for honesty
                SELECT date_trunc('month', MAX(create_date)) AS partial_month
                FROM payments WHERE payment_status = 'SUCCESS'
            ),
            first_purchase AS (
                SELECT user_id, date_trunc('month', MIN(create_date)) AS cohort_month
                FROM payments
                WHERE payment_status = 'SUCCESS'
                GROUP BY user_id
            ),
            activity AS (
                SELECT DISTINCT
                    fp.cohort_month,
                    p.user_id,
                    (EXTRACT(YEAR  FROM age(date_trunc('month', p.create_date), fp.cohort_month)) * 12
                   + EXTRACT(MONTH FROM age(date_trunc('month', p.create_date), fp.cohort_month)))::int AS month_offset
                FROM payments p
                JOIN first_purchase fp ON fp.user_id = p.user_id
                WHERE p.payment_status = 'SUCCESS'
                  AND date_trunc('month', p.create_date) < (SELECT partial_month FROM bounds)
            ),
            cohort_size AS (
                SELECT cohort_month, COUNT(*) AS n
                FROM first_purchase
                WHERE cohort_month < (SELECT partial_month FROM bounds)
                GROUP BY cohort_month
            )
            SELECT to_char(a.cohort_month, 'YYYY-MM') AS cohort,
                   a.month_offset,
                   cs.n AS cohort_users,
                   ROUND(100.0 * COUNT(DISTINCT a.user_id) / cs.n, 1) AS retention_pct
            FROM activity a
            JOIN cohort_size cs ON cs.cohort_month = a.cohort_month
            GROUP BY a.cohort_month, a.month_offset, cs.n
            ORDER BY a.cohort_month, a.month_offset
            """
        )
        if not rows:
            return json.dumps({"error": "No payment data to build cohorts"}, ensure_ascii=False)

        cohorts = sorted({r["cohort"] for r in rows})
        n_off = min(max_months, max(r["month_offset"] for r in rows) + 1)
        sizes = {r["cohort"]: r["cohort_users"] for r in rows}

        # cohort x month-offset matrix; NaN = months that haven't happened yet
        matrix = np.full((len(cohorts), n_off), np.nan)
        row_of = {c: i for i, c in enumerate(cohorts)}
        for r in rows:
            off = r["month_offset"]
            if 0 <= off < n_off:
                matrix[row_of[r["cohort"]]][off] = float(r["retention_pct"])

        fig, ax = plt.subplots(figsize=(1.4 * n_off + 3, 0.8 * len(cohorts) + 2), dpi=120)
        cmap = plt.cm.YlGnBu.copy()
        cmap.set_bad("#eeeeee")  # blank out future months
        im = ax.imshow(matrix, cmap=cmap, vmin=0, vmax=100, aspect="auto")

        ax.set_xticks(range(n_off))
        ax.set_xticklabels([f"+{i}" for i in range(n_off)])
        ax.set_yticks(range(len(cohorts)))
        ax.set_yticklabels([f"{c}  (n={sizes[c]:,})" for c in cohorts])
        ax.set_xlabel(_fa("ماه‌های پس از اولین خرید"))
        ax.set_title(_fa("نرخ ماندگاری کوهورت (خریدهای موفق)"))

        for i in range(len(cohorts)):
            for j in range(n_off):
                v = matrix[i][j]
                if not np.isnan(v):
                    ax.text(j, i, f"{v:.0f}%", ha="center", va="center",
                            color="white" if v >= 55 else "black", fontsize=9)

        fig.colorbar(im, ax=ax, label=_fa("درصد ماندگاری"))
        fig.tight_layout()

        fname = f"{uuid.uuid4().hex}.png"
        fig.savefig(CHARTS_DIR / fname)
        plt.close(fig)

        return json.dumps({
            "success": True,
            "markdown_image": f"![cohort retention heatmap](/charts/{fname})",
            "note": "Include markdown_image verbatim, then point out the month-offset where retention drops the most (the churn cliff).",
            "cohorts": len(cohorts),
            "month_offsets": n_off,
        }, ensure_ascii=False)

    except Exception as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)


def _metabase_env():
    """Return (client, dashboards_module) from the vendored `metabase` package."""
    from metabase import MetabaseClient
    from metabase import dashboards
    return MetabaseClient(), dashboards


class DashboardCard(BaseModel):
    """One question to place on a Metabase dashboard."""
    name: str = Field(description="Card title shown on the dashboard")
    sql: str = Field(description="A read-only SELECT, schema-qualified with vod.<table> (e.g. vod.payments)")
    display: str = Field(default="bar", description=(
        "Visualization: scalar (single KPI) | line (trend over time) | row (ranked categories "
        "with long labels, e.g. film titles — labels stay visible) | bar (few short categories) | "
        "funnel (stage progression: SQL returns stage, count ordered top to bottom) | pie (share, "
        "<=6 slices) | table (detail/multi-column)"
    ))
    width: str = Field(default="half", description="'full' for a full-width card (funnels, wide tables), 'half' otherwise")


@agent.tool
def create_metabase_dashboard(
    ctx: RunContext[None],
    title: str,
    cards: List[DashboardCard],
    dashboard_id: int = 0,
) -> str:
    """
    Create a REAL Metabase dashboard from SQL questions (or ADD cards to an existing one).

    Use when the user asks to build or save a dashboard in Metabase (داشبورد در متابیس بساز).
    When the user asks to ADD to / extend an existing dashboard (اضافه کن), pass its
    dashboard_id instead of creating a duplicate — find the id with list_metabase_dashboards
    if you don't know it.

    IMPORTANT: Metabase sees ALL schemas and defaults to `public`, so every card's SQL
    MUST schema-qualify vod tables (vod.payments, vod."user", ...) — unlike query_database
    here, which is already pinned to vod.

    Args:
        title: the dashboard title (ignored when dashboard_id is given)
        cards: list of {name, sql, display, width} questions
        dashboard_id: 0 = create a new dashboard; otherwise append cards to this dashboard

    Returns:
        JSON string; on success includes 'dashboard_url' to open in Metabase.
    """
    try:
        # Validate every card's SQL against the live DB BEFORE touching Metabase:
        # a card that errors or returns zero rows would render as a broken tile
        # ("No results!" / display error) — refuse and tell the model what's wrong.
        for c in cards:
            probe = c.sql.strip().rstrip(";")
            try:
                rows = db.execute_query(f"SELECT * FROM ({probe}) _probe LIMIT 1")
            except Exception as qe:
                return json.dumps({
                    "error": f"Card '{c.name}' SQL fails: {str(qe)[:200]}",
                    "hint": "Fix this query (test it with query_database) before creating the dashboard.",
                }, ensure_ascii=False)
            if not rows:
                return json.dumps({
                    "error": f"Card '{c.name}' query returns ZERO rows — the SQL logic is probably wrong.",
                    "hint": "Debug it with query_database first. Do NOT ship empty cards to a dashboard.",
                }, ensure_ascii=False)

        mb, dashboards = _metabase_env()

        specs = [
            {"name": c.name, "sql": c.sql, "display": c.display,
             "width": "full" if c.width == "full" else None}
            for c in cards
        ]
        if dashboard_id:
            result = dashboards.add_cards_to_dashboard(mb, dashboard_id, specs)
            return json.dumps({
                "success": True,
                "dashboard_url": result["url"],
                "cards_added": len(result["cards_added"]),
                "total_cards": result["total_cards"],
                "note": "Cards appended to the existing dashboard. Give the user the dashboard_url as a clickable link.",
            }, ensure_ascii=False)
        result = dashboards.build_dashboard(mb, title, specs, collection="personal")
        return json.dumps({
            "success": True,
            "dashboard_url": result["url"],
            "cards_created": len(result["card_ids"]),
            "note": "Give the user the dashboard_url as a clickable link.",
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({
            "error": f"{type(e).__name__}: {str(e)[:300]}",
            "hint": "If this looks like a network error, Metabase may be unreachable — check METABASE_PROXY in .env.",
        }, ensure_ascii=False)


@agent.tool
def list_metabase_dashboards(ctx: RunContext[None]) -> str:
    """
    List existing Metabase dashboards (id, name) so cards can be added to the right one.

    Use before create_metabase_dashboard when the user refers to an existing dashboard
    (e.g. "به همون داشبورد اضافه کن") and you don't already know its id.
    """
    try:
        mb, dashboards = _metabase_env()
        return json.dumps({"success": True, "dashboards": dashboards.list_dashboards(mb)}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"{type(e).__name__}: {str(e)[:300]}"}, ensure_ascii=False)


# Extra models offered in the UI dropdown, all built on the SAME configured
# provider/endpoint (reusing `provider` keeps them on OPENAI_BASE_URL; a bare
# "openai:<model>" string would instead force api.openai.com). pydantic-ai lists
# the agent's own model (the MODEL_NAME default) first, then these — ordered here
# roughly cheapest to most expensive. Heavy flagship/reasoning models are left
# out on purpose: this is a small dataset, so they add cost and latency without
# improving answers. Edit this dict for the models your endpoint serves.
WEB_MODELS = {
    "GPT-4.1 Nano · $": OpenAIResponsesModel(model_name="gpt-4.1-nano", provider=provider),
    "GPT-5 Mini · $$": OpenAIResponsesModel(model_name="gpt-5-mini", provider=provider),
    "GPT-4.1 Mini · $$": OpenAIResponsesModel(model_name="gpt-4.1-mini", provider=provider),
    "o3-mini · $$$ (reasoning)": OpenAIResponsesModel(model_name="o3-mini", provider=provider),
}

# Expose web interface (serve the locally patched HTML so the bidi/RTL CSS applies)
_UI_HTML = Path(__file__).parent / "ui_custom.html"
app = (
    agent.to_web(models=WEB_MODELS, html_source=_UI_HTML)
    if _UI_HTML.exists()
    else agent.to_web(models=WEB_MODELS)
)

# Serve generated chart images at /charts/<file>. Inserted BEFORE the UI's
# catch-all "/{id}" route so PNG requests are not swallowed by the HTML handler.
app.routes.insert(0, Mount("/charts", app=StaticFiles(directory=str(CHARTS_DIR))))

