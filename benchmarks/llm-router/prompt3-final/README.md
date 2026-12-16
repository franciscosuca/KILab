# Simple Blog

A small blog with visitor mode and admin mode. The front end is server-rendered with Jinja2. The back end is FastAPI. Data lives in one SQLite file.

## Project structure

```
blogapp/
├── main.py              FastAPI app, routes, templates
├── db.py                SQLite connection and schema
├── auth.py              password hashing and sessions
├── blog.py              post queries and writes
├── config.py            environment and .env loading
├── hash_password.py     creates an ADMIN_PASSWORD_HASH value
├── requirements.txt
├── start.sh             starts the server
├── .env.example         template for local credentials
├── templates/           Jinja2 pages
└── tests/               pytest suite
```

## Requirements

- Python 3.11 or newer
- FastAPI, Uvicorn, Jinja2, python-multipart, pytest, httpx

## Run

Create a virtual environment and install dependencies:

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create the admin password hash. The script prompts twice and prints only the hash:

```
python hash_password.py
```

Create the local `.env` file from the example and put the username and the printed hash in it:

```
cp .env.example .env
```

Edit `.env`:

```
ADMIN_USERNAME=admin
ADMIN_PASSWORD_HASH=pbkdf2_sha256$...
```

Keep `.env` out of version control. The repository already ignores it. The app reads credentials from environment variables or from `.env`; it does not contain a password.

Start the server:

```
./start.sh
```

Open http://127.0.0.1:8000. The visitor sees the post list. Visit `/admin` to log in.

`start.sh` needs the executable bit. If it is missing, run `chmod +x start.sh` once.

## Test

```
python -m pytest -q
```

The suite uses a temporary SQLite database per test and a fixed test password. It has 15 tests and covers visitor reads, visitor admin-page access, visitor write rejection with no data change over both HTML forms and the JSON API, admin login, wrong credentials, create, edit, delete, logout, empty input, missing posts, and API CRUD.

## JSON API

The HTML pages are server-rendered. The same write operations are available as JSON for scripts and tests:

- `POST /api/posts` with `{"title": "...", "body": "..."}` returns `201` and the post.
- `PATCH /api/posts/{id}` returns `200` and the updated post.
- `DELETE /api/posts/{id}` returns `204`.

All three require the admin session cookie and return `401` without it.

## Notes

- Passwords are stored as PBKDF2-HMAC-SHA256 hashes with a per-password salt and 260000 iterations.
- The session cookie is `httpOnly`, uses `SameSite=Lax`, and is scoped to `/`. Logging out deletes the server-side session and clears the cookie.
- Every write endpoint checks the session. An unauthenticated write returns HTTP 401 and changes nothing.
- Wrong usernames and wrong passwords produce the same generic error.
- There are no registrations, comment forms, external services, or frontend build step.