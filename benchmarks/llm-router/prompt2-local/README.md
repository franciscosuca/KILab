# Link Saver

A minimal personal link-saver built with FastAPI + SQLite.

## Run

```bash
bash run.sh
```

Then open <http://127.0.0.1:8000/> in a browser.

## API

| Method | Path | Description |
|--------|------|-------------|
| POST   | /links | Save a link. Body: `{"url": "...", "note": "..."}` |
| GET    | /links | Paginated list (default 20). Query: `?limit=20&offset=0` |
| GET    | /links/{id} | Single link |
| DELETE | /links/{id} | Delete (204) or 404 |

Validation rules:

- URL must start with `http://` or `https://` and be ≤ 2000 characters
- Note is optional, max 200 characters
- Duplicate URLs (normalized to canonical form) are rejected with 409
