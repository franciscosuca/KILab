# Link Saver

A small personal link saver built with FastAPI and SQLite.

## Run

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload
```

Open http://127.0.0.1:8000

## Test

```bash
pytest -q
```

The database is a single `links.db` file in the working directory. Set `LINK_DB` to use another file.

## Endpoints

- `POST /links` with `{"url": "...", "note": "..."}` creates a link (201). Invalid URLs, an empty URL, a URL over 2000 characters, a note over 200 characters, or a duplicate URL returns 400 or 409.
- `GET /links?limit=20&offset=0` returns a JSON array, newest first.
- `GET /links/{id}` returns one link or 404.
- `DELETE /links/{id}` deletes a link and returns 204, or 404 when it does not exist.

URLs are compared after lowercasing the scheme and host and removing a trailing slash.