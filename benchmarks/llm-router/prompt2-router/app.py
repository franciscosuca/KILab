import html
import os
import sqlite3
from contextlib import asynccontextmanager
from urllib.parse import urlsplit, urlunsplit

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel

DB_PATH = os.environ.get("LINK_DB", "links.db")


class LinkIn(BaseModel):
    url: str
    note: str = ""


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_conn()
    try:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS links (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT NOT NULL,
                    normalized_url TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
    finally:
        conn.close()


def normalize_url(raw: str) -> str:
    parts = urlsplit(raw.strip())
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower()
    port = parts.port

    if scheme == "http" and port == 80:
        port = None
    if scheme == "https" and port == 443:
        port = None
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"

    netloc = host
    if port is not None:
        netloc = f"{host}:{port}"

    path = parts.path.rstrip("/")
    return urlunsplit((scheme, netloc, path, parts.query, parts.fragment))


def validate_link(payload: LinkIn) -> tuple[str, str]:
    url = payload.url.strip()
    if len(url) > 2000:
        raise HTTPException(status_code=400, detail="URL must be at most 2000 characters")
    if len(payload.note) > 200:
        raise HTTPException(status_code=400, detail="Note must be at most 200 characters")

    try:
        parts = urlsplit(url)
        normalized = normalize_url(url)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid URL")

    if parts.scheme.lower() not in ("http", "https"):
        raise HTTPException(status_code=400, detail="URL must use http or https")
    if not parts.hostname:
        raise HTTPException(status_code=400, detail="URL must include a host")

    return url, normalized


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(lifespan=lifespan)


@app.post("/links", status_code=201)
def create_link(payload: LinkIn):
    original_url, normalized_url = validate_link(payload)
    conn = get_conn()
    try:
        with conn:
            cursor = conn.execute(
                "INSERT INTO links (url, normalized_url, note) VALUES (?, ?, ?)",
                (original_url, normalized_url, payload.note),
            )
        row = conn.execute(
            "SELECT id, url, note, created_at FROM links WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Duplicate URL")
    finally:
        conn.close()
    return dict(row)


@app.get("/links")
def list_links(
    limit: int = Query(20),
    offset: int = Query(0),
):
    if limit < 1:
        return []
    if offset < 0:
        offset = 0

    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT id, url, note, created_at FROM links ORDER BY id DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    finally:
        conn.close()
    return [dict(row) for row in rows]


@app.get("/links/{link_id}")
def get_link(link_id: int):
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT id, url, note, created_at FROM links WHERE id = ?",
            (link_id,),
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        raise HTTPException(status_code=404, detail="Link not found")
    return dict(row)


@app.delete("/links/{link_id}", status_code=204)
def delete_link(link_id: int):
    conn = get_conn()
    try:
        row = conn.execute("SELECT id FROM links WHERE id = ?", (link_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Link not found")
        with conn:
            conn.execute("DELETE FROM links WHERE id = ?", (link_id,))
    finally:
        conn.close()
    return Response(status_code=204)


def render_page(rows) -> str:
    items = []
    for row in rows:
        note = html.escape(row["note"]) or "<em>No note</em>"
        items.append(
            '<li><a href="{url}" target="_blank" rel="noopener">{text}</a>'
            "<p>{note}</p><small>#{id}</small></li>".format(
                url=html.escape(row["url"], quote=True),
                text=html.escape(row["url"]),
                note=note,
                id=row["id"],
            )
        )
    if not items:
        items.append("<li>No links yet.</li>")

    return """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Link Saver</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 48rem; margin: 2rem auto; padding: 0 1rem; }
    form { display: grid; gap: 0.5rem; margin-bottom: 1.5rem; }
    input, button { padding: 0.5rem; font-size: 1rem; }
    li { margin: 0.75rem 0; }
    a { color: #0b5fff; }
  </style>
</head>
<body>
  <h1>Link Saver</h1>
  <form id="link-form">
    <input name="url" type="url" placeholder="https://example.com" required maxlength="2000">
    <input name="note" placeholder="Note (max 200 characters)" maxlength="200">
    <button type="submit">Save link</button>
  </form>
  <ul id="links">
__ITEMS__
  </ul>
  <script>
    document.getElementById('link-form').addEventListener('submit', async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const payload = { url: form.url.value, note: form.note.value };
      const response = await fetch('/links', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (!response.ok) {
        alert(await response.text());
        return;
      }
      form.reset();
      location.reload();
    });
  </script>
</body>
</html>""".replace("__ITEMS__", "\n    ".join(items))


@app.get("/", response_class=HTMLResponse)
def index():
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT id, url, note, created_at FROM links ORDER BY id DESC LIMIT 50"
        ).fetchall()
    finally:
        conn.close()
    return HTMLResponse(render_page(rows))