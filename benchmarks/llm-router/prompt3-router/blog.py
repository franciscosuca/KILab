"""Blog routes and application factory."""

from __future__ import annotations

import os
import re
import secrets
import time
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from markupsafe import Markup, escape
from starlette.staticfiles import StaticFiles

import auth
import db

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES = Jinja2Templates(directory=str(BASE_DIR / "templates"))
SESSION_COOKIE = "blog_admin_session"
SESSION_HOURS = 8


def utc_now() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def format_timestamp(value: str) -> str:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return value
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def render_body(body: str) -> str:
    paragraphs = re.split(r"\n[ \t]*\n", body.strip())
    rendered = []
    for paragraph in paragraphs:
        text = str(escape(paragraph)).replace("\n", "<br>")
        rendered.append(f"<p>{text}</p>")
    return Markup("\n".join(rendered))


TEMPLATES.env.filters["timestamp"] = format_timestamp


def _rows(rows) -> list[dict]:
    return [dict(row) for row in rows]


def _db_path(request: Request) -> str:
    return request.app.state.db_path


def current_user(request: Request) -> Optional[dict]:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    token_hash = sha256(token.encode("utf-8")).hexdigest()
    row = db.fetch_one(
        _db_path(request),
        """
        SELECT users.id AS id, users.username AS username
        FROM sessions
        JOIN users ON users.id = sessions.user_id
        WHERE sessions.token_hash = ? AND sessions.expires_at > ?
        """,
        (token_hash, int(time.time())),
    )
    return dict(row) if row else None


def _wants_json(request: Request) -> bool:
    if "application/json" in request.headers.get("accept", ""):
        return True
    return request.headers.get("content-type", "").startswith("application/json")


def _unauthorized() -> JSONResponse:
    return JSONResponse(status_code=401, content={"detail": "Authentication required"})


async def _read_json(request: Request) -> dict:
    try:
        data = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")
    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail="Invalid JSON body")
    return data


async def _read_credentials(request: Request) -> tuple[str, str]:
    if request.headers.get("content-type", "").startswith("application/json"):
        data = await _read_json(request)
        return str(data.get("username", "")), str(data.get("password", ""))
    form = await request.form()
    return str(form.get("username", "")), str(form.get("password", ""))


async def _read_post_fields(request: Request) -> tuple[str, str]:
    if request.headers.get("content-type", "").startswith("application/json"):
        data = await _read_json(request)
        return str(data.get("title", "")), str(data.get("body", ""))
    form = await request.form()
    return str(form.get("title", "")), str(form.get("body", ""))


def _clean_post(title: str, body: str) -> Optional[tuple[str, str]]:
    title = title.strip()
    body = body.strip()
    if not title or not body:
        return None
    return title, body


def _validation_error(request: Request, post: dict, message: str):
    if _wants_json(request):
        return JSONResponse(status_code=400, content={"detail": message})
    return TEMPLATES.TemplateResponse(
        request,
        "admin/form.html",
        {"post": post, "error": message, "is_admin": True},
        status_code=400,
    )


router = APIRouter()


@router.get("/", response_class=HTMLResponse)
async def index(request: Request):
    posts = _rows(
        db.fetch_all(
            _db_path(request),
            "SELECT id, title, created_at FROM posts "
            "ORDER BY created_at DESC, id DESC",
        )
    )
    return TEMPLATES.TemplateResponse(
        request,
        "index.html",
        {"posts": posts, "is_admin": current_user(request) is not None},
    )


@router.get("/posts/{post_id}", response_class=HTMLResponse)
async def post_detail(request: Request, post_id: int):
    row = db.fetch_one(
        _db_path(request), "SELECT * FROM posts WHERE id = ?", (post_id,)
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Post not found")
    post = dict(row)
    post["body_html"] = render_body(post["body"])
    return TEMPLATES.TemplateResponse(
        request,
        "post.html",
        {"post": post, "is_admin": current_user(request) is not None},
    )


@router.get("/admin/login", response_class=HTMLResponse)
async def login_page(request: Request):
    if current_user(request) is not None:
        return RedirectResponse(url="/admin", status_code=303)
    return TEMPLATES.TemplateResponse(
        request,
        "admin/login.html",
        {"error": None, "is_admin": False},
    )


@router.post("/admin/login")
async def login(request: Request):
    username, password = await _read_credentials(request)
    row = db.fetch_one(
        _db_path(request),
        "SELECT id, password_hash FROM users WHERE username = ?",
        (username,),
    )
    if row is None:
        auth.verify_password(password, auth.DUMMY_HASH)
        valid = False
    else:
        valid = auth.verify_password(password, row["password_hash"])
    if not valid:
        message = "Invalid username or password."
        if _wants_json(request):
            return JSONResponse(status_code=401, content={"detail": message})
        return TEMPLATES.TemplateResponse(
            request,
            "admin/login.html",
            {"error": message},
            status_code=401,
        )
    token = secrets.token_urlsafe(32)
    token_hash = sha256(token.encode("utf-8")).hexdigest()
    now = int(time.time())
    db.execute(
        _db_path(request),
        "DELETE FROM sessions WHERE expires_at <= ?",
        (now,),
    )
    db.execute(
        _db_path(request),
        "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
        (token_hash, row["id"], now + SESSION_HOURS * 3600),
    )
    response = RedirectResponse(url="/admin", status_code=303)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_HOURS * 3600,
        httponly=True,
        samesite="lax",
        path="/",
        secure=bool(request.app.state.cookie_secure),
    )
    return response


@router.post("/admin/logout")
async def logout(request: Request):
    user = current_user(request)
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        db.execute(
            _db_path(request),
            "DELETE FROM sessions WHERE token_hash = ?",
            (sha256(token.encode("utf-8")).hexdigest(),),
        )
    response = RedirectResponse(url="/admin/login", status_code=303)
    response.delete_cookie(SESSION_COOKIE, path="/")
    if user is None:
        return JSONResponse(status_code=401, content={"detail": "Authentication required"})
    return response


@router.get("/admin", response_class=HTMLResponse)
async def admin_list(request: Request):
    if current_user(request) is None:
        return RedirectResponse(url="/admin/login", status_code=303)
    posts = _rows(
        db.fetch_all(
            _db_path(request),
            "SELECT * FROM posts ORDER BY created_at DESC, id DESC",
        )
    )
    return TEMPLATES.TemplateResponse(
        request, "admin/list.html", {"posts": posts, "is_admin": True}
    )


@router.get("/admin/posts/new", response_class=HTMLResponse)
async def new_post_page(request: Request):
    if current_user(request) is None:
        return RedirectResponse(url="/admin/login", status_code=303)
    return TEMPLATES.TemplateResponse(
        request,
        "admin/form.html",
        {"post": None, "error": None, "is_admin": True},
    )


@router.post("/admin/posts")
async def create_post(request: Request):
    if current_user(request) is None:
        return _unauthorized()
    title, body = await _read_post_fields(request)
    cleaned = _clean_post(title, body)
    if cleaned is None:
        return _validation_error(
            request,
            {"title": title, "body": body},
            "Title and body are required.",
        )
    title, body = cleaned
    now = utc_now()
    post_id = db.execute(
        _db_path(request),
        "INSERT INTO posts (title, body, created_at, updated_at) "
        "VALUES (?, ?, ?, ?)",
        (title, body, now, now),
    )
    if _wants_json(request):
        return JSONResponse(
            status_code=201, content={"id": post_id, "title": title}
        )
    return RedirectResponse(url="/admin", status_code=303)


@router.get("/admin/posts/{post_id}/edit", response_class=HTMLResponse)
async def edit_page(request: Request, post_id: int):
    if current_user(request) is None:
        return RedirectResponse(url="/admin/login", status_code=303)
    post = db.fetch_one(
        _db_path(request), "SELECT * FROM posts WHERE id = ?", (post_id,)
    )
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")
    return TEMPLATES.TemplateResponse(
        request,
        "admin/form.html",
        {"post": dict(post), "error": None, "is_admin": True},
    )


async def _update_post(request: Request, post_id: int):
    if current_user(request) is None:
        return _unauthorized()
    post = db.fetch_one(
        _db_path(request), "SELECT * FROM posts WHERE id = ?", (post_id,)
    )
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")
    title, body = await _read_post_fields(request)
    cleaned = _clean_post(title, body)
    if cleaned is None:
        return _validation_error(
            request,
            {"id": post_id, "title": title, "body": body},
            "Title and body are required.",
        )
    title, body = cleaned
    now = utc_now()
    db.execute(
        _db_path(request),
        "UPDATE posts SET title = ?, body = ?, updated_at = ? WHERE id = ?",
        (title, body, now, post_id),
    )
    if request.method in {"PUT", "PATCH", "DELETE"} or _wants_json(request):
        return JSONResponse(
            status_code=200, content={"id": post_id, "title": title}
        )
    return RedirectResponse(url="/admin", status_code=303)


@router.post("/admin/posts/{post_id}/edit")
async def update_post(request: Request, post_id: int):
    return await _update_post(request, post_id)


@router.put("/admin/posts/{post_id}")
async def update_post_api(request: Request, post_id: int):
    return await _update_post(request, post_id)


async def _delete_post(request: Request, post_id: int):
    if current_user(request) is None:
        return _unauthorized()
    post = db.fetch_one(
        _db_path(request), "SELECT id FROM posts WHERE id = ?", (post_id,)
    )
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")
    db.execute(_db_path(request), "DELETE FROM posts WHERE id = ?", (post_id,))
    if request.method in {"PUT", "PATCH", "DELETE"} or _wants_json(request):
        return JSONResponse(status_code=200, content={"deleted": post_id})
    return RedirectResponse(url="/admin", status_code=303)


@router.post("/admin/posts/{post_id}/delete")
async def delete_post(request: Request, post_id: int):
    return await _delete_post(request, post_id)


@router.delete("/admin/posts/{post_id}")
async def delete_post_api(request: Request, post_id: int):
    return await _delete_post(request, post_id)


def create_app(
    db_path: str, admin_username: str, admin_password_hash: str
) -> FastAPI:
    db.init_db(db_path)
    with db.connection(db_path) as conn:
        conn.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?) "
            "ON CONFLICT(username) DO UPDATE SET "
            "password_hash = excluded.password_hash",
            (admin_username, admin_password_hash),
        )
    app = FastAPI(title="Blog")
    app.state.db_path = str(db_path)
    app.state.cookie_secure = os.getenv("COOKIE_SECURE", "0") == "1"
    app.mount(
        "/static",
        StaticFiles(directory=str(BASE_DIR / "static")),
        name="static",
    )
    app.include_router(router)
    return app