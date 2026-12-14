"""Personal link saver: FastAPI + SQLite in a single file."""

import os
import sqlite3
from contextlib import contextmanager
from typing import Iterator
from urllib.parse import urlsplit

import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, field_validator

DB_PATH = os.environ.get("LINKS_DB", "links.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    url_key TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
"""

app = FastAPI(title="Link Saver")


def normalize_url(url: str) -> str:
    """Return the comparison key: lower scheme and host, no trailing slash."""
    parts = urlsplit(url)
    path = parts.path
    if path.endswith("/"):
        path = path[:-1]
    key = f"{parts.scheme.lower()}://{parts.netloc.lower()}{path}"
    if parts.query:
        key += "?" + parts.query
    return key


class LinkCreate(BaseModel):
    url: str = Field(..., max_length=2000)
    note: str = Field(default="", max_length=200)

    @field_validator("url")
    @classmethod
    def url_must_be_http(cls, value: str) -> str:
        value = value.strip()
        parts = urlsplit(value)
        if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
            raise ValueError("URL must start with http:// or https:// and contain a host")
        return value


class Link(BaseModel):
    id: int
    url: str
    note: str
    created_at: str


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(SCHEMA)
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _link(row: sqlite3.Row) -> Link:
    return Link(id=row["id"], url=row["url"], note=row["note"], created_at=row["created_at"])


@app.post("/links", response_model=Link, status_code=201)
def create_link(body: LinkCreate) -> Link:
    key = normalize_url(body.url)
    with _connect() as conn:
        try:
            cursor = conn.execute(
                "INSERT INTO links (url, note, url_key) VALUES (?, ?, ?)",
                (body.url, body.note, key),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="URL already saved")
        row = conn.execute(
            "SELECT id, url, note, created_at FROM links WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
    return _link(row)


@app.get("/links", response_model=list[Link])
def list_links(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> list[Link]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, url, note, created_at FROM links ORDER BY id DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    return [_link(row) for row in rows]


@app.get("/links/{link_id}", response_model=Link)
def get_link(link_id: int) -> Link:
    with _connect() as conn:
        row = conn.execute(
            "SELECT id, url, note, created_at FROM links WHERE id = ?",
            (link_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Link not found")
    return _link(row)


@app.delete("/links/{link_id}", status_code=204)
def delete_link(link_id: int) -> None:
    with _connect() as conn:
        cursor = conn.execute("DELETE FROM links WHERE id = ?", (link_id,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Link not found")


INDEX_HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Link Saver</title>
  <style>
    :root { color-scheme: light dark; }
    body { font-family: system-ui, sans-serif; max-width: 44rem; margin: 2rem auto; padding: 0 1rem; line-height: 1.45; }
    h1 { font-size: 1.4rem; }
    form { display: grid; gap: .5rem; margin-bottom: 1.25rem; }
    input, textarea { padding: .55rem; font: inherit; }
    textarea { min-height: 3rem; resize: vertical; }
    button { font: inherit; padding: .45rem .75rem; cursor: pointer; }
    #msg { min-height: 1.4em; color: #b00020; margin: 0 0 .5rem; }
    #msg.ok { color: #0a6b2e; }
    ul { list-style: none; margin: 0; padding: 0; }
    li { display: flex; flex-wrap: wrap; gap: .25rem .6rem; align-items: baseline; padding: .6rem 0; border-top: 1px solid rgba(128,128,128,.35); }
    li a { flex: 1 1 14rem; overflow-wrap: anywhere; }
    .note { flex: 1 1 100%; color: #666; font-size: .9rem; }
    .del { background: none; border: 0; color: #b00020; padding: .1rem .3rem; }
    .empty { color: #666; }
  </style>
</head>
<body>
  <h1>Link Saver</h1>
  <form id="form">
    <input id="url" type="url" placeholder="https://example.com" maxlength="2000" required>
    <textarea id="note" placeholder="Note (max 200 characters)" maxlength="200"></textarea>
    <button type="submit">Save link</button>
  </form>
  <p id="msg" role="status"></p>
  <ul id="list"></ul>
  <p id="empty" class="empty" hidden>No links saved yet.</p>
  <script>
    const form = document.getElementById('form');
    const urlInput = document.getElementById('url');
    const noteInput = document.getElementById('note');
    const list = document.getElementById('list');
    const empty = document.getElementById('empty');
    const msg = document.getElementById('msg');

    function el(tag, className, text) {
      const node = document.createElement(tag);
      if (className) node.className = className;
      if (text !== undefined && text !== null) node.textContent = text;
      return node;
    }

    function say(text, ok) {
      msg.textContent = text || '';
      msg.className = ok ? 'ok' : '';
    }

    async function load() {
      const response = await fetch('/links');
      if (!response.ok) { say('Could not load links.'); return; }
      const links = await response.json();
      list.replaceChildren();
      empty.hidden = links.length > 0;
      for (const link of links) {
        const item = el('li');
        if (/^https?:\/\//i.test(link.url)) {
          const anchor = el('a', null, link.url);
          anchor.href = link.url;
          anchor.target = '_blank';
          anchor.rel = 'noopener noreferrer';
          item.append(anchor);
        } else {
          item.append(el('span', null, link.url));
        }
        if (link.note) item.append(el('span', 'note', link.note));
        const remove = el('button', 'del', 'Delete');
        remove.type = 'button';
        remove.setAttribute('aria-label', 'Delete link ' + link.id);
        remove.addEventListener('click', () => removeLink(link.id));
        item.append(remove);
        list.append(item);
      }
    }

    async function removeLink(id) {
      const response = await fetch('/links/' + id, { method: 'DELETE' });
      if (!response.ok && response.status !== 404) { say('Delete failed.'); return; }
      say('Link deleted.', true);
      await load();
    }

    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      say('');
      const response = await fetch('/links', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url: urlInput.value, note: noteInput.value })
      });
      if (response.status === 409) { say('That link is already saved.'); return; }
      if (!response.ok) {
        let detail = '';
        try { detail = (await response.json()).detail || ''; } catch (error) { detail = ''; }
        say(typeof detail === 'string' ? detail : 'Could not save the link.');
        return;
      }
      form.reset();
      say('Link saved.', true);
      await load();
    });

    load();
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse(INDEX_HTML)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)