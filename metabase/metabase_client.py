#!/usr/bin/env python3
"""
metabase_client.py — a small, reusable, READ-ONLY client for a Metabase
instance, used here to create native-SQL questions and dashboards.

Credentials & config come ONLY from the environment (or a gitignored .env):
    METABASE_URL          e.g. https://metabase.example.com
    METABASE_USERNAME     your Metabase login email
    METABASE_PASSWORD     your Metabase password
    METABASE_PROXY        optional proxy URL (default "none" = direct). Set to
                          e.g. http://127.0.0.1:1087 only if your host needs it.
    METABASE_DATABASE_ID  optional: pin the database id used by run_sql()

The session token is cached to .mb_session (chmod 600) and reused until it
expires (a 401 transparently triggers one re-login). Credentials are never
printed, logged, or written anywhere but the in-memory request.

This client talks to the plain Metabase REST API (works on v0.48+).

Library use (run from the project root)
---------------------------------------
    from metabase import q                       # quick one-liner -> DataFrame
    q("SELECT count(*) FROM payments")
    from metabase import MetabaseClient           # the full client
    mb = MetabaseClient(); mb.run_sql("SELECT 1 AS x")
"""
from __future__ import annotations

import json
import os
import re
import stat
import sys
import time
from pathlib import Path
from typing import Any, Optional

import requests
from requests.adapters import HTTPAdapter

# pandas is imported lazily inside the methods that build DataFrames (run_sql,
# export_sql, schema_summary), so importing this module — e.g. to create
# dashboards via dashboards.py — does not require pandas.

try:  # urllib3 ships with requests; Retry path differs slightly by version
    from urllib3.util.retry import Retry
except Exception:  # pragma: no cover
    Retry = None

DEFAULT_PROXY = "none"  # go direct by default; set METABASE_PROXY to override
SESSION_FILE = Path(__file__).resolve().parent / ".mb_session"
ENV_FILE = Path(__file__).resolve().parent / ".env"
HTTP_TIMEOUT = (15, 120)  # (connect, read) seconds

# The local proxy tunnel flaps (exit node rotates, connections reset for a few
# seconds at a time), so transient connection errors are expected — retry them.
MAX_RETRIES = 6
BACKOFF = 0.8  # seconds; doubled each attempt, capped at BACKOFF_CAP
BACKOFF_CAP = 8.0  # ~28s total across retries — rides out longer proxy flaps
_RETRYABLE = (
    requests.exceptions.ConnectionError,
    requests.exceptions.Timeout,
    requests.exceptions.ChunkedEncodingError,
)


# --------------------------------------------------------------------------- #
# Tiny .env loader (no python-dotenv dependency). Only sets vars that are not
# already present in the real environment, so `export FOO=...` always wins.
# --------------------------------------------------------------------------- #
def _load_dotenv(path: Path = ENV_FILE) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


# --------------------------------------------------------------------------- #
# Read-only SQL guard. Defense-in-depth on top of Metabase's own permissions:
# a statement must be a single SELECT / WITH / EXPLAIN with no stacked
# statements and no data-modifying verbs (incl. data-modifying CTEs).
# --------------------------------------------------------------------------- #
_WRITE_VERBS = re.compile(
    r"\b(insert|update|delete|drop|alter|truncate|grant|revoke|create|merge|"
    r"copy|vacuum|reindex|refresh|call|do|lock|attach|detach)\b",
    re.IGNORECASE,
)


def _normalize_for_guard(sql: str) -> str:
    """Strip comments and blank out string/identifier literals so that text
    *inside* literals (e.g. WHERE title = 'price drop'; a note with ';') can't
    cause false positives in the ';' and write-keyword checks below."""
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)            # /* block */
    sql = re.sub(r"--[^\n]*", " ", sql)                             # -- line
    sql = re.sub(r"\$([A-Za-z0-9_]*)\$.*?\$\1\$", " '' ", sql, flags=re.DOTALL)  # $$..$$
    sql = re.sub(r"'(?:[^']|'')*'", " '' ", sql)                    # 'string'
    sql = re.sub(r'"(?:[^"]|"")*"', ' "" ', sql)                    # "identifier"
    return sql


class ReadOnlyViolation(ValueError):
    """Raised when a query is not a single read-only statement."""


def assert_read_only(sql: str) -> None:
    cleaned = _normalize_for_guard(sql).strip().rstrip(";").strip()
    if not cleaned:
        raise ReadOnlyViolation("Empty query.")
    if ";" in cleaned:
        raise ReadOnlyViolation(
            "Multiple statements are not allowed (found ';'). Run one query at a time."
        )
    first = cleaned.split(None, 1)[0].lower()
    if first not in ("select", "with", "explain"):
        raise ReadOnlyViolation(
            f"Only SELECT / WITH / EXPLAIN queries are allowed (got '{first}')."
        )
    hit = _WRITE_VERBS.search(cleaned)
    if hit:
        raise ReadOnlyViolation(
            f"Query rejected: contains the write keyword '{hit.group(0)}'. "
            "This guard is conservative; if it's a column/alias name, rename it "
            "in the query or tell Claude to relax the guard for this call."
        )


class MetabaseError(RuntimeError):
    pass


class MetabaseClient:
    def __init__(
        self,
        url: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        proxy: Optional[str] = None,
        database_id: Optional[int] = None,
    ):
        _load_dotenv()
        self.url = (url or os.environ.get("METABASE_URL", "")).rstrip("/")
        self._username = username or os.environ.get("METABASE_USERNAME")
        self._password = password or os.environ.get("METABASE_PASSWORD")
        if not self.url:
            raise MetabaseError("METABASE_URL is not set (env or .env).")

        proxy = proxy if proxy is not None else os.environ.get("METABASE_PROXY", DEFAULT_PROXY)
        self.session = requests.Session()
        if proxy and proxy.lower() not in ("none", "off", ""):
            self.session.proxies.update({"http": proxy, "https": proxy})
        self.proxy = proxy

        # Connection-level retries (re-establish the tunnel on a reset).
        if Retry is not None:
            try:
                retry = Retry(total=3, connect=3, read=2, backoff_factor=0.6,
                              status_forcelist=(502, 503, 504),
                              allowed_methods=frozenset(["GET", "POST"]),
                              raise_on_status=False)
            except TypeError:  # older urllib3 uses method_whitelist
                retry = Retry(total=3, connect=3, read=2, backoff_factor=0.6,
                              status_forcelist=(502, 503, 504))
            adapter = HTTPAdapter(max_retries=retry)
            self.session.mount("https://", adapter)
            self.session.mount("http://", adapter)

        env_db = os.environ.get("METABASE_DATABASE_ID")
        self._database_id = database_id if database_id is not None else (
            int(env_db) if env_db and env_db.isdigit() else None
        )
        self._token: Optional[str] = self._load_cached_token()

    # ----- auth ----------------------------------------------------------- #
    def _load_cached_token(self) -> Optional[str]:
        try:
            data = json.loads(SESSION_FILE.read_text())
            if data.get("url") == self.url and data.get("token"):
                return data["token"]
        except Exception:
            pass
        return None

    def _cache_token(self, token: str) -> None:
        try:
            SESSION_FILE.write_text(json.dumps({"url": self.url, "token": token}))
            SESSION_FILE.chmod(stat.S_IRUSR | stat.S_IWUSR)  # 0600
        except Exception:
            pass  # caching is best-effort; never fatal

    def _send(self, method: str, url: str, **kwargs) -> requests.Response:
        """session.request with backoff retries for transient proxy resets.

        Only network-level errors are retried; HTTP status codes (incl. 401)
        are returned to the caller untouched so real auth failures fail fast.
        """
        last: Optional[Exception] = None
        for attempt in range(MAX_RETRIES + 1):
            try:
                return self.session.request(method, url, timeout=HTTP_TIMEOUT, **kwargs)
            except _RETRYABLE as e:
                last = e
                if attempt < MAX_RETRIES:
                    time.sleep(min(BACKOFF * (2 ** attempt), BACKOFF_CAP))
        raise MetabaseError(
            f"Network error after {MAX_RETRIES + 1} attempts — the proxy tunnel "
            f"({self.proxy}) may be down/flapping. Last error: "
            f"{type(last).__name__}: {str(last)[:200]}"
        )

    def authenticate(self, force: bool = False) -> str:
        if self._token and not force:
            return self._token
        if not self._username or not self._password:
            raise MetabaseError(
                "METABASE_USERNAME / METABASE_PASSWORD are not set (env or .env)."
            )
        resp = self._send(
            "POST",
            f"{self.url}/api/session",
            json={"username": self._username, "password": self._password},
        )
        if resp.status_code != 200:
            # Never echo credentials; surface only the server's message.
            raise MetabaseError(
                f"Login failed (HTTP {resp.status_code}): {resp.text[:300]}"
            )
        token = resp.json().get("id")
        if not token:
            raise MetabaseError("Login response did not contain a session token.")
        self._token = token
        self._cache_token(token)
        return token

    def _headers(self) -> dict[str, str]:
        return {"X-Metabase-Session": self.authenticate(), "Content-Type": "application/json"}

    def _request(self, method: str, path: str, **kwargs) -> Any:
        """Call the API, re-authenticating once on a 401 (expired token)."""
        url = f"{self.url}{path}"
        resp = self._send(method, url, headers=self._headers(), **kwargs)
        if resp.status_code == 401:
            self.authenticate(force=True)
            resp = self._send(method, url, headers=self._headers(), **kwargs)
        if resp.status_code >= 400:
            raise MetabaseError(f"{method} {path} -> HTTP {resp.status_code}: {resp.text[:300]}")
        if not resp.content:
            return None
        return resp.json()

    # ----- metadata ------------------------------------------------------- #
    def list_databases(self) -> list[dict]:
        data = self._request("GET", "/api/database")
        # Metabase may return a bare list or {"data": [...]}.
        if isinstance(data, dict):
            data = data.get("data", [])
        return [
            {"id": d.get("id"), "name": d.get("name"), "engine": d.get("engine"),
             "is_sample": d.get("is_sample", False)}
            for d in data
        ]

    def default_database_id(self) -> int:
        """Resolve which database run_sql() targets when none is given."""
        if self._database_id is not None:
            return self._database_id
        dbs = self.list_databases()
        real = [d for d in dbs if not d.get("is_sample")] or dbs
        if not real:
            raise MetabaseError("No databases visible to this account.")
        # Prefer a postgres engine if there are several.
        pg = [d for d in real if (d.get("engine") or "").startswith("postgres")]
        chosen = (pg or real)[0]
        self._database_id = chosen["id"]
        return self._database_id

    def get_schema(self, database_id: Optional[int] = None) -> dict:
        db_id = database_id if database_id is not None else self.default_database_id()
        return self._request("GET", f"/api/database/{db_id}/metadata")

    def schema_summary(self, database_id: Optional[int] = None) -> pd.DataFrame:
        """Flatten get_schema() into one row per (table, column)."""
        import pandas as pd
        meta = self.get_schema(database_id)
        rows = []
        for t in meta.get("tables", []):
            for f in t.get("fields", []):
                rows.append({
                    "schema": t.get("schema"),
                    "table": t.get("name"),
                    "column": f.get("name"),
                    "type": f.get("database_type") or f.get("base_type"),
                })
            if not t.get("fields"):
                rows.append({"schema": t.get("schema"), "table": t.get("name"),
                             "column": None, "type": None})
        return pd.DataFrame(rows)

    # ----- queries -------------------------------------------------------- #
    def run_sql(self, sql: str, database_id: Optional[int] = None) -> pd.DataFrame:
        """Run a READ-ONLY native query and return rows as a DataFrame."""
        import pandas as pd
        assert_read_only(sql)
        db_id = database_id if database_id is not None else self.default_database_id()
        payload = {
            "database": db_id,
            "type": "native",
            "native": {"query": sql},
            "parameters": [],
        }
        result = self._request("POST", "/api/dataset", json=payload)
        if result is None:
            raise MetabaseError("Empty response from /api/dataset.")
        if result.get("status") == "failed" or result.get("error"):
            msg = result.get("error") or result.get("error_type") or "unknown error"
            raise MetabaseError(f"Query failed: {msg}")
        data = result.get("data", {})
        cols = [c.get("display_name") or c.get("name") for c in data.get("cols", [])]
        rows = data.get("rows", [])
        df = pd.DataFrame(rows, columns=cols if cols else None)
        return df

    def export_sql(self, sql: str, database_id: Optional[int] = None) -> pd.DataFrame:
        """Run a READ-ONLY native query through the CSV export endpoint.

        /api/dataset (run_sql) silently truncates at 2,000 rows; the export
        endpoint /api/dataset/csv returns up to ~1M rows. Use this for large
        aggregate pulls (snapshots), run_sql for interactive queries.
        """
        import io
        import pandas as pd

        assert_read_only(sql)
        db_id = database_id if database_id is not None else self.default_database_id()
        payload = {
            "database": db_id,
            "type": "native",
            "native": {"query": sql},
            "parameters": [],
        }
        url = f"{self.url}/api/dataset/csv"
        # The export endpoint wants form-encoded `query`, not a JSON body.
        # format_rows=false keeps values machine-readable (no locale formatting).
        form = {"query": json.dumps(payload), "format_rows": "false"}

        def _post() -> requests.Response:
            return self._send(
                "POST", url,
                headers={"X-Metabase-Session": self.authenticate()},
                data=form,
            )

        resp = _post()
        if resp.status_code == 401:
            self.authenticate(force=True)
            resp = _post()
        if resp.status_code >= 400:
            raise MetabaseError(
                f"POST /api/dataset/csv -> HTTP {resp.status_code}: {resp.text[:300]}"
            )
        return pd.read_csv(io.StringIO(resp.text))


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def _cli(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0

    # A bare query (anything that isn't a known subcommand) is treated as `sql`,
    # so `python3 -m metabase "SELECT ..."` works without typing `sql`.
    if argv[0] not in ("databases", "schema", "sql"):
        argv = ["sql"] + argv
    cmd, rest = argv[0], argv[1:]
    try:
        mb = MetabaseClient()
    except MetabaseError as e:
        print(f"config error: {e}", file=sys.stderr)
        return 2

    import pandas as pd  # lazy (module keeps pandas optional for dashboards.py)

    pd.set_option("display.max_rows", 200)
    pd.set_option("display.max_columns", 50)
    pd.set_option("display.width", 200)

    try:
        if cmd == "databases":
            for d in mb.list_databases():
                flag = " (sample)" if d.get("is_sample") else ""
                print(f"  id={d['id']:<3} {d['name']}  [{d['engine']}]{flag}")
            return 0

        if cmd == "schema":
            db_id = int(rest[0]) if rest else None
            df = mb.schema_summary(db_id)
            print(f"# database id = {mb.default_database_id()}")
            print(f"# {df['table'].nunique()} tables, {len(df)} columns\n")
            for table, grp in df.groupby("table"):
                print(f"{table}")
                for _, r in grp.iterrows():
                    if r["column"]:
                        print(f"    {r['column']:<28} {r['type']}")
                print()
            return 0

        if cmd == "sql":
            csv = "--csv" in rest
            rest = [a for a in rest if a != "--csv"]
            db_id = None
            if "--db" in rest:
                i = rest.index("--db")
                db_id = int(rest[i + 1])
                del rest[i:i + 2]
            if not rest:
                print("usage: sql \"<query>\" [--db ID] [--csv]", file=sys.stderr)
                return 2
            df = mb.run_sql(rest[0], db_id)
            if csv:
                print(df.to_csv(index=False))
            else:
                print(df.to_string(index=False))
                print(f"\n[{len(df)} rows x {len(df.columns)} cols]")
            return 0

        print(f"unknown command: {cmd}\n", file=sys.stderr)
        print(__doc__)
        return 2
    except (MetabaseError, ReadOnlyViolation) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(_cli(sys.argv[1:]))
