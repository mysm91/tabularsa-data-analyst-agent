"""metabase/dashboards.py — create Metabase questions (cards) and dashboards.

This is the WRITE companion to the read-only query client in metabase_client.py.
It reuses MetabaseClient for auth, the proxy tunnel, and retry/backoff, but adds
the few POST/PUT calls needed to build a dashboard from native-SQL questions.

Design notes
------------
- Cards are native-SQL "questions". The SQL still passes assert_read_only(), so a
  dashboard can never embed a writing query.
- New objects go into the caller's PERSONAL collection by default, so the shared
  bootcamp space is not cluttered. Pass collection_id=None explicitly for root.
- Metabase here is v0.58: the dashboard grid is 24 columns wide, and cards are
  attached by PUT /api/dashboard/{id} with a `dashcards` array (new cards use a
  negative temporary id).
"""
from __future__ import annotations

from typing import Any, Optional

from .metabase_client import MetabaseClient, MetabaseError, assert_read_only

# Display types Metabase understands for a native question.
_VALID_DISPLAYS = {"table", "bar", "line", "pie", "area", "row", "scalar", "scatter", "combo", "funnel"}

# 24-wide grid (Metabase v0.50+). Two cards per row.
_GRID_WIDTH = 24
_CARD_W = 12
_CARD_H = 8


def _default_viz_settings(display: str) -> dict:
    """Per-display defaults that make cards readable without hand-tuning.

    The big one: vertical bar charts with many categories hide every x-axis
    label (they only appear on hover). rotate-45 keeps them visible.
    """
    if display == "bar":
        return {"graph.x_axis.axis_enabled": "rotate-45",
                "graph.max_categories_enabled": False}
    if display == "row":
        # show every category — no "Other" bucket collapsing the tail
        return {"graph.max_categories_enabled": False}
    return {}


def current_user_id(mb: MetabaseClient) -> Optional[int]:
    me = mb._request("GET", "/api/user/current")
    return me.get("id") if isinstance(me, dict) else None


def personal_collection_id(mb: MetabaseClient) -> Optional[int]:
    """The id of the caller's personal collection (None -> save to root)."""
    uid = current_user_id(mb)
    if uid is None:
        return None
    cols = mb._request("GET", "/api/collection")
    if isinstance(cols, dict):
        cols = cols.get("data", [])
    for c in cols or []:
        if c.get("personal_owner_id") == uid:
            return c.get("id")
    return None


def create_native_card(
    mb: MetabaseClient,
    name: str,
    sql: str,
    display: str = "bar",
    collection_id: Optional[int] = None,
    visualization_settings: Optional[dict] = None,
    database_id: Optional[int] = None,
) -> dict:
    """Create a native-SQL question (card). Returns the created card JSON."""
    assert_read_only(sql)  # a dashboard card may only run a read-only SELECT
    display = display if display in _VALID_DISPLAYS else "table"
    if visualization_settings is None:
        visualization_settings = _default_viz_settings(display)
    db_id = database_id if database_id is not None else mb.default_database_id()
    payload = {
        "name": name,
        "dataset_query": {
            "database": db_id,
            "type": "native",
            "native": {"query": sql, "template-tags": {}},
        },
        "display": display,
        "visualization_settings": visualization_settings or {},
        "collection_id": collection_id,
    }
    card = mb._request("POST", "/api/card", json=payload)
    if not isinstance(card, dict) or "id" not in card:
        raise MetabaseError(f"Card creation returned no id: {str(card)[:200]}")
    return card


def create_dashboard(
    mb: MetabaseClient,
    name: str,
    collection_id: Optional[int] = None,
    description: Optional[str] = None,
) -> dict:
    payload: dict[str, Any] = {"name": name, "collection_id": collection_id}
    if description:
        payload["description"] = description
    dash = mb._request("POST", "/api/dashboard", json=payload)
    if not isinstance(dash, dict) or "id" not in dash:
        raise MetabaseError(f"Dashboard creation returned no id: {str(dash)[:200]}")
    return dash


def _layout_dashcards(cards: list[tuple[int, bool]], start_row: int = 0) -> list[dict]:
    """Grid positions for new dashcards: full-width cards own a 24-col row,
    the rest flow two-per-row. Negative ids mark NEW dashcards for Metabase."""
    dashcards = []
    row, col, row_h = start_row, 0, 0
    for i, item in enumerate(cards):
        cid, full = item[0], item[1]
        tall = item[2] if len(item) > 2 else False
        h = 22 if tall else _CARD_H
        if full and col > 0:  # close the half-filled row first
            row, col = row + _CARD_H, 0
        dashcards.append({
            "id": -(i + 1),
            "card_id": cid,
            "row": row,
            "col": 0 if full else col,
            "size_x": _GRID_WIDTH if full else _CARD_W,
            "size_y": h,
            "series": [],
            "parameter_mappings": [],
            "visualization_settings": {},
        })
        if full:
            row, col = row + h, 0
            row_h = 0
        else:
            row_h = max(row_h, h)
            col += _CARD_W
            if col >= _GRID_WIDTH:
                row, col, row_h = row + row_h, 0, 0
    return dashcards


def _slim_existing_dashcard(dc: dict) -> dict:
    """Reduce a GET-returned dashcard to the fields PUT expects back."""
    return {k: dc.get(k) for k in (
        "id", "card_id", "row", "col", "size_x", "size_y",
        "series", "parameter_mappings", "visualization_settings",
    )}


def _create_cards(mb: MetabaseClient, specs: list[dict], collection_id: Optional[int]) -> list[tuple[int, bool]]:
    """Create one native card per spec; returns [(card_id, full_width), ...]."""
    out = []
    for s in specs:
        card = create_native_card(
            mb,
            name=s["name"],
            sql=s["sql"],
            display=s.get("display", "bar"),
            collection_id=collection_id,
            visualization_settings=s.get("visualization_settings"),
        )
        # row charts auto-bucket categories that don't fit the card height into
        # "Other" — give them a tall card so every category renders
        tall = s.get("display") == "row"
        out.append((card["id"], s.get("width") == "full", tall))
    return out


def place_cards(mb: MetabaseClient, dashboard_id: int, card_ids: list[int]) -> dict:
    """Back-compat: lay out plain half-width cards two-per-row (replaces layout)."""
    dashcards = _layout_dashcards([(cid, False) for cid in card_ids])
    return mb._request("PUT", f"/api/dashboard/{dashboard_id}", json={"dashcards": dashcards})


def list_dashboards(mb: MetabaseClient) -> list[dict]:
    """All dashboards visible to the account: [{id, name, collection_id}, ...]."""
    dashes = mb._request("GET", "/api/dashboard")
    if isinstance(dashes, dict):
        dashes = dashes.get("data", [])
    return [
        {"id": d.get("id"), "name": d.get("name"), "collection_id": d.get("collection_id")}
        for d in (dashes or [])
        if not d.get("archived")
    ]


def add_cards_to_dashboard(mb: MetabaseClient, dashboard_id: int, specs: list[dict]) -> dict:
    """Append new question cards BELOW the existing cards of a dashboard."""
    if not specs:
        raise MetabaseError("No card specs provided.")
    dash = mb._request("GET", f"/api/dashboard/{dashboard_id}")
    if not isinstance(dash, dict) or "id" not in dash:
        raise MetabaseError(f"Dashboard {dashboard_id} not found.")
    existing = [_slim_existing_dashcard(dc) for dc in dash.get("dashcards", [])]
    bottom = max((dc["row"] + dc["size_y"] for dc in existing), default=0)

    new_cards = _create_cards(mb, specs, dash.get("collection_id"))
    new_dashcards = _layout_dashcards(new_cards, start_row=bottom)
    mb._request("PUT", f"/api/dashboard/{dashboard_id}",
                json={"dashcards": existing + new_dashcards})
    return {
        "dashboard_id": dashboard_id,
        "url": f"{mb.url}/dashboard/{dashboard_id}",
        "cards_added": [cid for cid, _ in new_cards],
        "total_cards": len(existing) + len(new_cards),
    }


def build_dashboard(
    mb: MetabaseClient,
    title: str,
    specs: list[dict],
    collection: str = "personal",
    description: Optional[str] = None,
) -> dict:
    """Create one native card per spec and assemble them into a NEW dashboard.

    specs: [{"name", "sql", "display", "width": "full"|None, "visualization_settings": dict|None}, ...]
    collection: "personal" (default) -> caller's personal collection; "root" -> top level.
    Returns {"dashboard_id", "url", "card_ids", "collection_id"}.
    """
    if not specs:
        raise MetabaseError("No card specs provided.")
    collection_id = personal_collection_id(mb) if collection == "personal" else None

    cards = _create_cards(mb, specs, collection_id)
    dash = create_dashboard(mb, title, collection_id=collection_id, description=description)
    dashcards = _layout_dashcards(cards)
    mb._request("PUT", f"/api/dashboard/{dash['id']}", json={"dashcards": dashcards})

    return {
        "dashboard_id": dash["id"],
        "url": f"{mb.url}/dashboard/{dash['id']}",
        "card_ids": [cid for cid, _ in cards],
        "collection_id": collection_id,
    }
