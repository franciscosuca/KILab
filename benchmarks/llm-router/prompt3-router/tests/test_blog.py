from __future__ import annotations

import re
import secrets

import pytest
from fastapi.testclient import TestClient

import auth
from blog import create_app

ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = secrets.token_urlsafe(32)

SESSION_COOKIE = "blog_admin_session"


def make_client(tmp_path):
    app = create_app(
        db_path=str(tmp_path / "test.db"),
        admin_username=ADMIN_USERNAME,
        admin_password_hash=auth.hash_password(ADMIN_PASSWORD),
    )
    return TestClient(app, follow_redirects=False)


@pytest.fixture()
def client(tmp_path):
    with make_client(tmp_path) as test_client:
        yield test_client


def login(client):
    response = client.post(
        "/admin/login",
        data={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD},
    )
    assert response.status_code == 303
    return response


def create_post(client, title, body):
    response = client.post("/admin/posts", json={"title": title, "body": body})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_visitor_sees_post_list(client):
    login(client)
    post_id = create_post(client, "First Post", "Hello visitors.")
    response = client.get("/")
    assert response.status_code == 200
    assert "First Post" in response.text
    assert f"/posts/{post_id}" in response.text


def test_visitor_reads_full_post(client):
    login(client)
    post_id = create_post(
        client, "Full Body", "First paragraph.\n\nSecond paragraph."
    )
    response = client.get(f"/posts/{post_id}")
    assert response.status_code == 200
    assert "First paragraph." in response.text
    assert "Second paragraph." in response.text
    assert "<p>First paragraph.</p>" in response.text
    assert "<p>Second paragraph.</p>" in response.text


def test_visitor_cannot_open_admin_pages(client):
    for path in ["/admin", "/admin/posts/new", "/admin/posts/1/edit"]:
        response = client.get(path)
        assert response.status_code == 303
        assert response.headers["location"] == "/admin/login"
    login_page = client.get("/admin/login")
    assert login_page.status_code == 200
    assert "New post" not in login_page.text
    assert "Log out" not in login_page.text


def test_visitor_write_rejected_and_nothing_changes(client):
    login(client)
    post_id = create_post(client, "Original", "Original body.")
    client.post("/admin/logout")
    before = client.get("/").text
    responses = [
        client.post(
            "/admin/posts",
            json={"title": "Hacked", "body": "Hacked body."},
        ),
        client.post(
            f"/admin/posts/{post_id}/edit",
            json={"title": "Hacked", "body": "Hacked body."},
        ),
        client.post(f"/admin/posts/{post_id}/delete"),
        client.delete(f"/admin/posts/{post_id}"),
    ]
    for response in responses:
        assert response.status_code in (401, 403)
    assert client.get("/").text == before
    post = client.get(f"/posts/{post_id}").text
    assert "Original body." in post
    assert "Hacked" not in post


def test_admin_login_with_correct_password_succeeds(client):
    response = login(client)
    assert response.headers["location"] == "/admin"
    set_cookie = response.headers["set-cookie"]
    assert "httponly" in set_cookie.lower()
    assert "samesite=lax" in set_cookie.lower()
    admin_page = client.get("/admin")
    assert admin_page.status_code == 200
    assert "Admin" in admin_page.text
    assert "New post" in admin_page.text


def test_wrong_password_shows_one_generic_error(client):
    wrong_password = client.post(
        "/admin/login",
        data={"username": ADMIN_USERNAME, "password": "wrong-password"},
    )
    wrong_user = client.post(
        "/admin/login",
        data={"username": "no-such-user", "password": "wrong-password"},
    )
    assert wrong_password.status_code == 401
    assert wrong_user.status_code == 401
    assert "Invalid username or password." in wrong_password.text
    assert "Invalid username or password." in wrong_user.text
    assert wrong_password.text == wrong_user.text
    assert "not found" not in wrong_password.text.lower()
    assert "unknown" not in wrong_password.text.lower()
    assert client.get("/admin").status_code == 303


def test_admin_creates_post(client):
    login(client)
    post_id = create_post(client, "Admin Created", "Body created by admin.")
    assert "Admin Created" in client.get("/").text
    post = client.get(f"/posts/{post_id}")
    assert post.status_code == 200
    assert "Body created by admin." in post.text


def test_admin_creates_post_with_html_form(client):
    login(client)
    response = client.post(
        "/admin/posts",
        data={"title": "Form Post", "body": "Form body."},
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/admin"
    index = client.get("/").text
    assert "Form Post" in index
    match = re.search(r'/posts/(\d+)">Form Post</a>', index)
    assert match
    post = client.get(f"/posts/{match.group(1)}")
    assert post.status_code == 200
    assert "Form body." in post.text


def test_admin_edits_post(client):
    login(client)
    post_id = create_post(client, "Old Title", "Old body.")
    response = client.post(
        f"/admin/posts/{post_id}/edit",
        data={"title": "New Title", "body": "New body."},
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/admin"
    edited = client.get(f"/posts/{post_id}").text
    assert "New Title" in edited
    assert "New body." in edited
    assert "Old Title" not in edited
    assert "Old body." not in edited
    admin_page = client.get("/admin").text
    assert "New Title" in admin_page
    assert "Old Title" not in admin_page


def test_admin_deletes_post(client):
    login(client)
    post_id = create_post(client, "To Delete", "Delete me.")
    response = client.post(f"/admin/posts/{post_id}/delete")
    assert response.status_code == 303
    assert response.headers["location"] == "/admin"
    assert client.get(f"/posts/{post_id}").status_code == 404
    assert "To Delete" not in client.get("/").text
    assert "To Delete" not in client.get("/admin").text


def test_logout_clears_session(client):
    login(client)
    assert client.get("/admin").status_code == 200
    old_cookie = client.cookies.get(SESSION_COOKIE)
    assert old_cookie
    response = client.post("/admin/logout")
    assert response.status_code == 303
    assert response.headers["location"] == "/admin/login"
    client.cookies.set(SESSION_COOKIE, old_cookie)
    assert client.get("/admin").status_code == 303


def test_admin_link_only_when_logged_in(client):
    assert 'href="/admin"' not in client.get("/").text
    login(client)
    assert 'href="/admin"' in client.get("/").text


def test_visitor_cannot_edit_or_delete(client):
    login(client)
    post_id = create_post(client, "Protected", "Protected body.")
    client.post("/admin/logout")
    edit = client.post(
        f"/admin/posts/{post_id}/edit",
        data={"title": "Hacked", "body": "Hacked body."},
    )
    delete = client.post(f"/admin/posts/{post_id}/delete")
    assert edit.status_code in (401, 403)
    assert delete.status_code in (401, 403)
    post = client.get(f"/posts/{post_id}").text
    assert "Protected body." in post
    assert "Hacked" not in post


def test_unknown_post_returns_404(client):
    assert client.get("/posts/999999").status_code == 404


def test_admin_cannot_create_empty_post(client):
    login(client)
    response = client.post(
        "/admin/posts",
        data={"title": "   ", "body": "   "},
    )
    assert response.status_code == 400
    assert "No posts yet." in client.get("/").text


def test_admin_can_create_post_with_json(client):
    login(client)
    response = client.post(
        "/admin/posts",
        json={"title": "JSON Post", "body": "JSON body."},
    )
    assert response.status_code == 201
    assert response.json()["title"] == "JSON Post"
    assert "JSON Post" in client.get("/").text


def test_admin_can_update_and_delete_with_json(client):
    login(client)
    post_id = create_post(client, "JSON Update", "JSON old body.")
    update = client.put(
        f"/admin/posts/{post_id}",
        json={"title": "JSON Updated", "body": "JSON new body."},
    )
    assert update.status_code == 200
    assert "JSON new body." in client.get(f"/posts/{post_id}").text
    delete = client.delete(f"/admin/posts/{post_id}")
    assert delete.status_code == 200
    assert client.get(f"/posts/{post_id}").status_code == 404