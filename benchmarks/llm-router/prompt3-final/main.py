from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from jinja2 import Environment, FileSystemLoader, select_autoescape
from pydantic import BaseModel

from auth import create_session, delete_session, get_session, verify_password
from blog import create_post, delete_post, get_post, list_posts, update_post
from config import admin_credentials
from db import init_db

BASE_DIR = Path(__file__).resolve().parent
templates = Environment(
    loader=FileSystemLoader(str(BASE_DIR / "templates")),
    autoescape=select_autoescape(),
)


def render(name: str, status_code: int = 200, **context):
    return HTMLResponse(templates.get_template(name).render(**context), status_code=status_code)


def paragraphs(text: str):
    blocks = [
        block.strip()
        for block in text.replace("\r\n", "\n").split("\n\n")
        if block.strip()
    ]
    return blocks or [text.strip()]


templates.filters["paragraphs"] = paragraphs


def current_user(request: Request):
    return get_session(request.cookies.get("session_id"))


def write_denied(request: Request):
    if current_user(request) is None:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    return None


class PostIn(BaseModel):
    title: str
    body: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    admin_credentials()
    init_db()
    yield


app = FastAPI(lifespan=lifespan)


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return render(
        "index.html",
        posts=list_posts(),
        is_admin=current_user(request) is not None,
    )


@app.get("/post/{post_id}", response_class=HTMLResponse)
def view_post(request: Request, post_id: int):
    post = get_post(post_id)
    if post is None:
        return render("404.html", status_code=404, is_admin=False)
    return render(
        "post.html",
        post=post,
        is_admin=current_user(request) is not None,
    )


@app.get("/admin/login", response_class=HTMLResponse)
def admin_login_page(request: Request):
    if current_user(request) is not None:
        return RedirectResponse("/admin", status_code=303)
    return render("admin_login.html", error=None, is_admin=False)


@app.post("/admin/login", response_class=HTMLResponse)
async def admin_login(request: Request):
    form = await request.form()
    username = str(form.get("username", ""))
    password = str(form.get("password", ""))
    expected_username, password_hash = admin_credentials()
    username_ok = username == expected_username
    password_ok = verify_password(password, password_hash)
    if username_ok and password_ok:
        token = create_session(expected_username)
        response = RedirectResponse("/admin", status_code=303)
        response.set_cookie(
            "session_id",
            token,
            httponly=True,
            samesite="lax",
            path="/",
        )
        return response
    return render(
        "admin_login.html",
        error="Invalid username or password.",
        is_admin=False,
        status_code=401,
    )


@app.get("/admin", response_class=HTMLResponse)
def admin_index(request: Request):
    if current_user(request) is None:
        return RedirectResponse("/admin/login", status_code=303)
    return render("admin.html", posts=list_posts(), is_admin=True)


@app.get("/admin/new", response_class=HTMLResponse)
def admin_new_page(request: Request):
    if current_user(request) is None:
        return RedirectResponse("/admin/login", status_code=303)
    return render("new_post.html", error=None, is_admin=True)


@app.post("/admin/posts")
async def admin_create_post(request: Request):
    denied = write_denied(request)
    if denied is not None:
        return denied
    form = await request.form()
    title = str(form.get("title", "")).strip()
    body = str(form.get("body", "")).strip()
    if not title or not body:
        return render(
            "new_post.html",
            error="Title and body are required.",
            is_admin=True,
            status_code=400,
        )
    create_post(title, body)
    return RedirectResponse("/admin", status_code=303)


@app.get("/admin/edit/{post_id}", response_class=HTMLResponse)
def admin_edit_page(request: Request, post_id: int):
    if current_user(request) is None:
        return RedirectResponse("/admin/login", status_code=303)
    post = get_post(post_id)
    if post is None:
        return render("404.html", status_code=404, is_admin=True)
    return render("edit_post.html", post=post, error=None, is_admin=True)


@app.post("/admin/posts/{post_id}/edit")
async def admin_edit_post(request: Request, post_id: int):
    denied = write_denied(request)
    if denied is not None:
        return denied
    form = await request.form()
    title = str(form.get("title", "")).strip()
    body = str(form.get("body", "")).strip()
    if not title or not body:
        post = get_post(post_id)
        if post is None:
            return render("404.html", status_code=404, is_admin=True)
        return render(
            "edit_post.html",
            post=post,
            error="Title and body are required.",
            is_admin=True,
            status_code=400,
        )
    if not update_post(post_id, title, body):
        return render("404.html", status_code=404, is_admin=True)
    return RedirectResponse("/admin", status_code=303)


@app.post("/admin/posts/{post_id}/delete")
async def admin_delete_post(request: Request, post_id: int):
    denied = write_denied(request)
    if denied is not None:
        return denied
    delete_post(post_id)
    return RedirectResponse("/admin", status_code=303)


@app.post("/admin/logout")
def admin_logout(request: Request):
    denied = write_denied(request)
    if denied is not None:
        return denied
    delete_session(request.cookies.get("session_id"))
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie("session_id", path="/")
    return response


@app.post("/api/posts", status_code=201)
def api_create_post(request: Request, payload: PostIn):
    denied = write_denied(request)
    if denied is not None:
        return denied
    title = payload.title.strip()
    body = payload.body.strip()
    if not title or not body:
        return JSONResponse({"error": "Title and body are required."}, status_code=400)
    post_id = create_post(title, body)
    return JSONResponse(get_post(post_id), status_code=201)


@app.patch("/api/posts/{post_id}")
def api_update_post(post_id: int, request: Request, payload: PostIn):
    denied = write_denied(request)
    if denied is not None:
        return denied
    title = payload.title.strip()
    body = payload.body.strip()
    if not title or not body:
        return JSONResponse({"error": "Title and body are required."}, status_code=400)
    if not update_post(post_id, title, body):
        return JSONResponse({"error": "Post not found."}, status_code=404)
    return JSONResponse(get_post(post_id))


@app.delete("/api/posts/{post_id}")
def api_delete_post(post_id: int, request: Request):
    denied = write_denied(request)
    if denied is not None:
        return denied
    if not delete_post(post_id):
        return JSONResponse({"error": "Post not found."}, status_code=404)
    return Response(status_code=204)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)