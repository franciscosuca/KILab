from conftest import TEST_PASSWORD, login, posts_from_db, seed


def test_visitor_sees_post_list_newest_first(client):
    seed("First post", "First body.")
    seed("Second post", "Second body.")
    response = client.get("/")
    assert response.status_code == 200
    assert response.text.index("Second post") < response.text.index("First post")
    assert 'href="/admin"' not in response.text


def test_visitor_reads_full_post(client):
    post_id = seed(
        "Full body post",
        "First paragraph.\n\nSecond paragraph.\n\nThird paragraph.",
    )
    response = client.get(f"/post/{post_id}")
    assert response.status_code == 200
    assert "Full body post" in response.text
    assert "First paragraph." in response.text
    assert "Second paragraph." in response.text
    assert "Third paragraph." in response.text
    assert response.text.count("<p>") == 3


def test_visitor_cannot_open_admin_pages(client):
    seed("Secret post", "Secret body.")
    for path in ["/admin", "/admin/new", "/admin/edit/1"]:
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 303
        assert response.headers["location"] == "/admin/login"
        assert "Secret post" not in response.text
        assert "New post" not in response.text


def test_visitor_write_rejected_without_change(client):
    post_id = seed("Original title", "Original body.")
    before = posts_from_db()
    response = client.post(
        "/admin/posts",
        data={"title": "Hacked", "body": "Hacked body."},
        follow_redirects=False,
    )
    assert response.status_code == 401
    response = client.post(
        f"/admin/posts/{post_id}/edit",
        data={"title": "Changed", "body": "Changed."},
        follow_redirects=False,
    )
    assert response.status_code == 401
    response = client.post(
        f"/admin/posts/{post_id}/delete",
        follow_redirects=False,
    )
    assert response.status_code == 401
    after = posts_from_db()
    assert before == after
    assert len(after) == 1
    assert after[0]["title"] == "Original title"


def test_admin_login_with_correct_password_succeeds(client):
    response = login(client)
    assert response.status_code == 303
    assert response.headers["location"] == "/admin"
    set_cookie = response.headers.get("set-cookie", "")
    assert "session_id=" in set_cookie
    assert "HttpOnly" in set_cookie
    page = client.get("/admin")
    assert page.status_code == 200
    assert "Log out" in page.text


def test_wrong_password_shows_one_generic_error(client):
    wrong_password = login(client, password="wrong password")
    assert wrong_password.status_code == 401
    assert "Invalid username or password." in wrong_password.text
    assert "session_id" not in wrong_password.headers.get("set-cookie", "").lower()

    wrong_username = login(client, username="someone-else", password=TEST_PASSWORD)
    assert wrong_username.status_code == 401
    assert "Invalid username or password." in wrong_username.text
    assert "Invalid username or password." in wrong_password.text


def test_admin_creates_post(client):
    login(client)
    response = client.post(
        "/admin/posts",
        data={"title": "New post", "body": "Line one.\n\nLine two."},
        follow_redirects=False,
    )
    assert response.status_code == 303
    posts = posts_from_db()
    assert len(posts) == 1
    assert posts[0]["title"] == "New post"
    page = client.get("/")
    assert "New post" in page.text
    detail = client.get(f"/post/{posts[0]['id']}")
    assert "Line one." in detail.text
    assert "Line two." in detail.text


def test_admin_edits_post(client):
    login(client)
    post_id = seed("Old title", "Old body.")
    edit_page = client.get(f"/admin/edit/{post_id}")
    assert edit_page.status_code == 200
    assert "Old title" in edit_page.text
    assert "Old body." in edit_page.text
    response = client.post(
        f"/admin/posts/{post_id}/edit",
        data={"title": "New title", "body": "New body."},
        follow_redirects=False,
    )
    assert response.status_code == 303
    posts = posts_from_db()
    assert len(posts) == 1
    assert posts[0]["id"] == post_id
    assert posts[0]["title"] == "New title"
    assert posts[0]["body"] == "New body."
    detail = client.get(f"/post/{post_id}")
    assert "New title" in detail.text
    assert "New body." in detail.text
    assert "Old title" not in detail.text


def test_admin_deletes_post(client):
    login(client)
    post_id = seed("To delete", "Delete me.")
    response = client.post(
        f"/admin/posts/{post_id}/delete",
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert posts_from_db() == []
    assert client.get(f"/post/{post_id}").status_code == 404
    assert "To delete" not in client.get("/").text


def test_logout_clears_session(client):
    login(client)
    assert client.get("/admin").status_code == 200
    response = client.post("/admin/logout", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert "Max-Age=0" in response.headers.get("set-cookie", "")
    admin_page = client.get("/admin", follow_redirects=False)
    assert admin_page.status_code == 303
    assert admin_page.headers["location"] == "/admin/login"
    response = client.post(
        "/admin/posts",
        data={"title": "After logout", "body": "Nope."},
        follow_redirects=False,
    )
    assert response.status_code == 401
    assert "After logout" not in client.get("/").text


def test_admin_cannot_create_empty_post(client):
    login(client)
    response = client.post(
        "/admin/posts",
        data={"title": "", "body": "Body"},
        follow_redirects=False,
    )
    assert response.status_code == 400
    assert posts_from_db() == []


def test_missing_post_returns_404(client):
    assert client.get("/post/99999").status_code == 404


def test_visitor_logout_rejected(client):
    response = client.post("/admin/logout", follow_redirects=False)
    assert response.status_code == 401


def test_visitor_api_writes_rejected_without_change(client):
    post_id = seed("Original title", "Original body.")
    before = posts_from_db()
    response = client.post(
        "/api/posts",
        json={"title": "API hack", "body": "API hacked body."},
    )
    assert response.status_code == 401
    response = client.patch(
        f"/api/posts/{post_id}",
        json={"title": "API changed", "body": "API changed body."},
    )
    assert response.status_code == 401
    response = client.delete(f"/api/posts/{post_id}")
    assert response.status_code == 401
    assert posts_from_db() == before


def test_admin_crud_via_api(client):
    login(client)
    created = client.post(
        "/api/posts",
        json={"title": "API post", "body": "First paragraph.\n\nSecond paragraph."},
    )
    assert created.status_code == 201
    post_id = created.json()["id"]
    assert client.get(f"/post/{post_id}").status_code == 200
    updated = client.patch(
        f"/api/posts/{post_id}",
        json={"title": "API updated", "body": "Updated body."},
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "API updated"
    page = client.get(f"/post/{post_id}")
    assert "API updated" in page.text
    assert "Updated body." in page.text
    deleted = client.delete(f"/api/posts/{post_id}")
    assert deleted.status_code == 204
    assert client.get(f"/post/{post_id}").status_code == 404