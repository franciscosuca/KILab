"""Personal link saver: FastAPI + SQLite.

Run with:  uvicorn app:app --reload
"""

import os
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timezone
from typing import Iterator
from urllib.parse import urlsplit, urlunsplit

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

MAX_URL_LENGTH = 2000
MAX_NOTE_LENGTH = 200
DEFAULT_LIMIT = 20

SCHEMA = """
CREATE TABLE IF NOT EXISTS links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    normalized_url TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_links_created_at
    ON links (created_at DESC, id DESC);
"""


def db_path() -> str:
    return os.environ.get("LINK_DB", "links.db")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    return conn


_ready_dbs = set()
_ready_lock = threading.Lock()


def ensure_db() -> None:
    """Create the schema once per database file."""
    path = os.path.abspath(db_path())
    with _ready_lock:
        if path not in _ready_dbs:
            with closing(get_connection()) as conn:
                conn.executescript(SCHEMA)
            _ready_dbs.add(path)


def get_db() -> Iterator[sqlite3.Connection]:
    ensure_db()
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()


def normalize_url(raw: str) -> str:
    """Lowercase scheme and host, drop the trailing slash, keep the rest."""
    parts = urlsplit(raw)
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        raise ValueError("URL must start with http:// or https://")
    if not parts.netloc:
        raise ValueError("URL must include a host")

    try:
        port = parts.port
    except ValueError as exc:
        raise ValueError("URL has an invalid port") from exc

    host = (parts.hostname or "").lower()
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"

    userinfo = ""
    if "@" in parts.netloc:
        userinfo = parts.netloc.rsplit("@", 1)[0] + "@"

    default_port = 443 if scheme == "https" else 80
    netloc = userinfo + host
    if port is not None and port != default_port:
        netloc += f":{port}"

    path = parts.path
    if path.endswith("/"):
        path = path.rstrip("/")

    return urlunsplit((scheme, netloc, path, parts.query, parts.fragment))


class LinkCreate(BaseModel):
    url: str
    note: str = ""


class Link(BaseModel):
    id: int
    url: str
    note: str
    created_at: str


app = FastAPI(title="Link Saver")


@app.post("/links", status_code=201, response_model=Link)
def create_link(
    payload: LinkCreate,
    conn: sqlite3.Connection = Depends(get_db),
) -> Link:
    raw = payload.url.strip()
    if len(raw) > MAX_URL_LENGTH:
        raise HTTPException(status_code=400, detail=f"URL must be at most {MAX_URL_LENGTH} characters")
    if len(payload.note) > MAX_NOTE_LENGTH:
        raise HTTPException(status_code=400, detail=f"Note must be at most {MAX_NOTE_LENGTH} characters")
    if not raw:
        raise HTTPException(status_code=400, detail="URL must not be empty")

    try:
        normalized = normalize_url(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    with conn:
        try:
            cur = conn.execute(
                "INSERT INTO links (url, note, normalized_url, created_at) VALUES (?, ?, ?, ?)",
                (raw, payload.note, normalized, created_at),
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail="Duplicate URL") from exc
        row = conn.execute("SELECT * FROM links WHERE id = ?", (cur.lastrowid,)).fetchone()

    return Link(**dict(row))


@app.get("/links", response_model=list[Link])
def list_links(
    limit: int = Query(DEFAULT_LIMIT, ge=1),
    offset: int = Query(0, ge=0),
    conn: sqlite3.Connection = Depends(get_db),
) -> list[Link]:
    rows = conn.execute(
        "SELECT * FROM links ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
        (limit, offset),
    ).fetchall()
    return [Link(**dict(row)) for row in rows]


@app.get("/links/{link_id}", response_model=Link)
def get_link(
    link_id: int,
    conn: sqlite3.Connection = Depends(get_db),
) -> Link:
    row = conn.execute("SELECT * FROM links WHERE id = ?", (link_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Link not found")
    return Link(**dict(row))


@app.delete("/links/{link_id}", status_code=204)
def delete_link(
    link_id: int,
    conn: sqlite3.Connection = Depends(get_db),
) -> Response:
    with conn:
        cur = conn.execute("DELETE FROM links WHERE id = ?", (link_id,))
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Link not found")
    return Response(status_code=204)


PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Link Saver</title>
  <style>
    :root { color-scheme: light dark; }
    body { font: 16px/1.5 system-ui, sans-serif; max-width: 46rem; margin: 2rem auto; padding: 0 1rem; }
    h1 { font-size: 1.6rem; }
    form { display: grid; gap: 0.75rem; margin-bottom: 1.5rem; }
    label { display: grid; gap: 0.25rem; font-weight: 600; }
    input { padding: 0.55rem; font: inherit; border: 1px solid #8888; border-radius: 6px; }
    button { padding: 0.55rem 1rem; font: inherit; border: 0; border-radius: 6px; background: #2563eb; color: white; cursor: pointer; }
    #message { min-height: 1.5em; color: #b91c1c; }
    ul { list-style: none; padding: 0; display: grid; gap: 0.75rem; }
    li { border: 1px solid #8884; border-radius: 8px; padding: 0.75rem; }
    li a { font-weight: 600; word-break: break-all; }
    li p { margin: 0.35rem 0 0; white-space: pre-wrap; }
    li button { margin-top: 0.5rem; background: #dc2626; padding: 0.3rem 0.6rem; font-size: 0.85rem; }
  </style>
</head>
<body>
  <h1>Link Saver</h1>
  <form id="link-form">
    <label>URL
      <input id="url" name="url" type="url" required maxlength="2000" placeholder="https://example.com">
    </label>
    <label>Note
      <input id="note" name="note" maxlength="200" placeholder="Why I saved this">
    </label>
    <button type="submit">Save link</button>
  </form>
  <p id="message" role="status"></p>
  <ul id="links"></ul>
  <script>
    const form = document.getElementById("link-form");
    const message = document.getElementById("message");
    const list = document.getElementById("links");

    async function load() {
      const res = await fetch("/links?limit=50");
      const links = await res.json();
      list.replaceChildren();
      for (const link of links) {
        const li = document.createElement("li");

        const a = document.createElement("a");
        a.href = link.url;
        a.textContent = link.url;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        li.append(a);

        if (link.note) {
          const p = document.createElement("p");
          p.textContent = link.note;
          li.append(p);
        }

        const del = document.createElement("button");
        del.type = "button";
        del.textContent = "Delete";
        del.addEventListener("click", async () => {
          await fetch("/links/" + link.id, { method: "DELETE" });
          load();
        });
        li.append(del);

        list.append(li);
      }
    }

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      message.textContent = "";
      const body = {
        url: document.getElementById("url").value,
        note: document.getElementById("note").value,
      };
      const res = await fetch("/links", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (res.ok) {
        form.reset();
        await load();
      } else {
        const data = await res.json().catch(() => ({}));
        message.textContent = data.detail || "Could not save link";
      }
    });

    load();
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse(PAGE)