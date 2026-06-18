"""Metabase REST client + dashboard builder.

Run from the project root:

    from metabase import q                 # one-liner -> pandas DataFrame
    q("SELECT count(*) FROM payments")

    from metabase import MetabaseClient     # the full client, for repeated use
    mb = MetabaseClient()
    mb.run_sql("SELECT 1")

    from metabase import dashboards         # build_dashboard / add_cards_to_dashboard
"""
from typing import Optional

from .metabase_client import (
    MetabaseClient,
    MetabaseError,
    ReadOnlyViolation,
    assert_read_only,
)

__all__ = [
    "MetabaseClient", "MetabaseError", "ReadOnlyViolation", "assert_read_only",
    "client", "q", "dbs", "schema",
]

_client: Optional[MetabaseClient] = None


def client() -> MetabaseClient:
    """Return a lazily-created, reused client (one login per Python session)."""
    global _client
    if _client is None:
        _client = MetabaseClient()
    return _client


def q(sql: str, database_id: Optional[int] = None):
    """Run read-only SQL, return a pandas DataFrame. Usage: `from metabase import q`."""
    return client().run_sql(sql, database_id)


def dbs():
    """List databases visible to your account."""
    return client().list_databases()


def schema(database_id: Optional[int] = None):
    """Return a DataFrame of (schema, table, column, type)."""
    return client().schema_summary(database_id)
