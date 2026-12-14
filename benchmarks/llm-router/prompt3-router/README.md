# Blog

A small full-stack blog with visitor mode and admin mode.

The visitor can read the post list and full posts. The admin can log in, create,
edit, delete, and log out. The app uses FastAPI, uvicorn, SQLite, Jinja2
server-rendered pages, and plain HTML forms. There is no build step and no
frontend framework.

## Project structure

```
blog/
├── main.py                 # production entry point and configuration
├── blog.py                 # app factory and routes
├── auth.py                 # password hashing and verification
├── db.py                   # SQLite schema and queries
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── .env.example
├── tools/hash_password.py  # creates a password hash
├── templates/
│   ├── base.html
│   ├── index.html
│   ├── post.html
│   └── admin/
│       ├── login.html
│       ├── list.html
│       └── form.html
├── static/style.css
└── tests/test_blog.py
```

## Requirements

- Docker with the Docker Compose plugin, or Python 3.11+ for local runs.
- No external services, database server, or auth provider.

## Run with Docker

1. Copy the example environment file:

   ```sh
   cp .env.example .env
   ```

2. Set `ADMIN_PASSWORD` in `.env` to a password you choose. Keep `.env` out of
   version control. The app stores only a PBKDF2 hash in SQLite.

3. Build and start the app:

   ```sh
   docker compose up --build
   ```

4. Open <http://localhost:8000>.

The app starts without a rebuild only after the image exists:

```sh
docker compose up
```

To generate a password hash instead of using `ADMIN_PASSWORD`:

```sh
docker run --rm -v "$PWD":/app -w /app blog-app python tools/hash_password.py
```

Build the image first if needed:

```sh
docker build -t blog-app .
```

Then use the printed hash as `ADMIN_PASSWORD_HASH` in `.env`. You can also set
`ADMIN_PASSWORD` once; the app hashes it at startup and stores only the hash in
the database.

## Run locally

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export ADMIN_PASSWORD="choose-a-password"
uvicorn main:app --host 0.0.0.0 --port 8000
```

Open <http://localhost:8000>. The database file is `data/blog.db` by default.
Set `BLOG_DB` to change it. Set `ADMIN_PASSWORD_HASH` to a generated hash to
avoid a plain-text environment value.

## Run the tests

Inside Docker:

```sh
docker build -t blog-app .
docker run --rm blog-app pytest -q
```

Locally:

```sh
pip install -r requirements.txt
pytest -q
```

The test suite creates a temporary SQLite database for each test. It does not
touch the production database.

## Credentials

There is one admin account. The username comes from `ADMIN_USERNAME` and
defaults to `admin`. The password comes from `ADMIN_PASSWORD_HASH` or
`ADMIN_PASSWORD`. The app never writes a plain-text password to the database.
`tools/hash_password.py` prints a PBKDF2-SHA256 hash from a password you choose.

The session cookie is named `blog_admin_session`, is `HttpOnly`, uses
`SameSite=Lax`, and expires after eight hours. Logout deletes the server-side
session row and clears the cookie.

## Routes

Visitor routes:

- `GET /` — post list, newest first.
- `GET /posts/{id}` — full post body.

Admin routes:

- `GET /admin/login` — login form.
- `POST /admin/login` — login.
- `GET /admin` — admin post list.
- `GET /admin/posts/new` — create form.
- `POST /admin/posts` — create.
- `GET /admin/posts/{id}/edit` — edit form.
- `POST /admin/posts/{id}/edit` — update.
- `POST /admin/posts/{id}/delete` — delete.
- `POST /admin/logout` — logout.

Write endpoints also accept JSON bodies and return JSON when the request
`Accept` or `Content-Type` is JSON. The HTML forms use form-encoded bodies.
Every write endpoint checks the admin session first and returns `401` for an
anonymous caller. Unauthenticated `GET /admin` pages redirect to the login
page.

## Definition of done

- [ ] The server starts with one command.
- [ ] A visitor sees the post list at `/`.
- [ ] A visitor opens a post and sees the full body.
- [ ] An admin logs in with the configured credentials.
- [ ] An admin creates a post.
- [ ] An admin edits a post.
- [ ] An admin deletes a post.
- [ ] An admin logs out and the session stops working.
- [ ] A visitor sees the new post after the admin creates it.
- [ ] A visitor cannot open admin pages.
- [ ] A visitor cannot write through an admin endpoint; the request returns
      `401` or `403` and the data does not change.
- [ ] Wrong credentials show one generic error.
- [ ] The database stores a password hash, not a plain-text password.
- [ ] The test suite passes with one command.