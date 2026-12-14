"""Personal link saver – single-file FastAPI application."""

from __future__ import annotations

import re
import sqlite3
import uuid
from datetime import datetime, timezone
from html import escape as html_escape

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, field_validator

# ── Database ──────────────────────────────────────────────────────────────

DB_PATH = "links.db"


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def _init_db() -> None:
    conn = _get_conn()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS links (
            id         TEXT PRIMARY KEY,
            url        TEXT NOT NULL,
            note       TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            UNIQUE(url)
        )
        """
    )
    conn.commit()
    conn.close()


# ── Pydantic models ───────────────────────────────────────────────────────

class LinkCreate(BaseModel):
    url: str
    note: str = ""

    @field_validator("url")
    @classmethod
    def _validate_url(cls, v: str) -> str:
        if not re.match(r"^https?://", v):
            raise ValueError("URL must start with http:// or https://")
        return v


# ── Normalization helpers ─────────────────────────────────────────────────

def _normalize_url(raw: str) -> str:
    """Canonical form for deduplication."""
    normalized = raw.strip()
    # lowercase scheme + host, keep path (case-sensitive) + trailing slash as-is
    normalized = re.sub(
        r"(https?://)([^/?]*)",
        lambda m: f"{m.group(1)}{m.group(2).lower()}",
        normalized,
        flags=re.IGNORECASE,
    )
    return normalized


def _parse_url(raw: str) -> str:
    """Parse user input; always return with scheme."""
    raw = raw.strip()
    if raw.startswith("http"):
        return raw
    return "http://" + raw


# ── App ───────────────────────────────────────────────────────────────────

app = FastAPI(title="Link Saver")
_init_db()


@app.post("/links", status_code=201)
def create_link(body: LinkCreate) -> JSONResponse:
    normalized = _normalize_url(body.url)
    conn = _get_conn()
    try:
        cur = conn.execute(
            "SELECT 1 FROM links WHERE url = ?", (normalized,)
        )
    finally:
        found = cur.fetchone()
        conn.close()

    if found:
        raise HTTPException(409, "URL already saved")

    link_id = str(uuid.uuid4())
    created_at = datetime.now(timezone.utc).isoformat()
    conn = _get_conn()
    try:
        conn.execute(
            "INSERT INTO links (id, url, note, created_at) VALUES (?,?,?,?)",
            (link_id, normalized, body.note, created_at),
        )
        conn.commit()
    finally:
        conn.close()

    return JSONResponse(
        {"id": link_id, "url": normalized, "note": body.note, "created_at": created_at},
        status_code=201,
    )


@app.get("/links")
def list_links(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> JSONResponse:
    conn = _get_conn()
    try:
        rows = conn.execute(
            "SELECT id, url, note, created_at FROM links ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    finally:
        conn.close()

    return JSONResponse(
        [
            {
                "id": r[0],
                "url": r[1],
                "note": r[2],
                "created_at": r[3],
            }
            for r in rows
        ]
    )


@app.get("/links/{link_id}")
def get_link(link_id: str) -> JSONResponse:
    conn = _get_conn()
    try:
        row = conn.execute(
            "SELECT id, url, note, created_at FROM links WHERE id = ?",
            (link_id,),
        ).fetchone()
    finally:
        conn.close()

    if not row:
        raise HTTPException(404, "Link not found")

    return JSONResponse(
        {
            "id": row[0],
            "url": row[1],
            "note": row[2],
            "created_at": row[3],
        }
    )


@app.delete("/links/{link_id}")
def delete_link(link_id: str) -> Response:
    from fastapi.responses import Response

    conn = _get_conn()
    try:
        cursor = conn.execute(
            "SELECT 1 FROM links WHERE id = ?", (link_id,)
        )
    finally:
        found = cursor.fetchone()
        conn.close()
    if found:
        conn2 = _get_conn()
        try:
            conn2.execute("DELETE FROM links WHERE id = ?", (link_id,))
            conn2.commit()
        finally:
            conn2.close()
        return Response(status_code=204)
    raise HTTPException(404, "Link not found")


# ── HTML front-end (served at /) ──────────────────────────────────────────

def _render_links(links: list[dict]) -> str:
    items = ""
    for link in links:
        note_display = (
            f" <em>– {html_escape(link['note'])}</em>"
            if link.get("note")
            else ""
        )
        items += (
            f"<li><a href=\"{html_escape(link['url'])}\" target=\"_blank\">"
            f"{html_escape(link['url'])}</a>{note_display}</li>\n"
        )
    return items


HTML_TEMPLATE = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Link Saver</title>
<style>
body {{ font-family: system-ui, sans-serif; max-width: 640px; margin: 2rem auto; padding: 0 1rem; }}
h1 {{ margin-bottom: 0; }}
input, textarea {{ width: 100%; box-sizing: border-box; padding: 0.5rem; margin: 0.25rem 0; }}
button {{ padding: 0.5rem 1rem; cursor: pointer; }}
ul {{ list-style: none; padding: 0; }}
li {{ padding: 0.5rem 0; border-bottom: 1px solid #eee; }}
a {{ color: #0066cc; }}
.error {{ color: #c00; }}
</style>
</head>
<body>
<h1>Link Saver</h1>

<form method="post" action="/links" style="margin-bottom: 2rem;">
  <input type="url" name="url" placeholder="https://example.com" required>
  <input type="text" name="note" placeholder="Note (optional, 200 chars)">
  <button type="submit">Save</button>
  {errors}
</form>

{now}

<ul id="links">
{links}
</ul>
</body>
</html>"""


def _index_body(request: Request) -> str:
    conn = _get_conn()
    try:
        rows = conn.execute(
            "SELECT id, url, note FROM links ORDER BY created_at DESC LIMIT 50"
        ).fetchall()
    finally:
        conn.close()
    html = HTML_TEMPLATE.format(
        errors=" ",
        now='<small>links saved</small>',
        links=_render_links(
            [{"id": r[0], "url": r[1], "note": r[2]} for r in rows]
        ),
    )
    return html


@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    return HTMLResponse(_index_body(request))


# ── Startup ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
