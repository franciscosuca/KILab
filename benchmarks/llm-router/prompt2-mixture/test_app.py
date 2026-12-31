import pytest
from fastapi.testclient import TestClient

import app as app_module


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "DB_PATH", str(tmp_path / "test.db"))
    with TestClient(app_module.app) as test_client:
        yield test_client


def add(client, url, note=""):
    response = client.post("/links", json={"url": url, "note": note})
    assert response.status_code == 201, response.text
    return response.json()


def test_create_valid(client):
    response = client.post("/links", json={"url": "https://example.com/page", "note": "docs"})
    assert response.status_code == 201
    body = response.json()
    assert body["url"] == "https://example.com/page"
    assert body["note"] == "docs"
    assert isinstance(body["id"], int)
    assert body["created_at"]


@pytest.mark.parametrize("url", ["ftp://example.com", "javascript:alert(1)", "example.com", ""])
def test_reject_invalid_url(client, url):
    assert client.post("/links", json={"url": url}).status_code == 422


def test_reject_over_length_limits(client):
    long_url = "https://example.com/" + "a" * 1999
    assert len(long_url) > 2000
    assert client.post("/links", json={"url": long_url}).status_code == 422
    assert client.post("/links", json={"url": "https://example.com", "note": "x" * 201}).status_code == 422
    assert client.post("/links", json={"url": "https://example.com", "note": "x" * 200}).status_code == 201


def test_duplicate_url_normalized(client):
    add(client, "https://example.com/page", "first")
    assert client.post("/links", json={"url": "HTTPS://EXAMPLE.COM/page/"}).status_code == 409
    assert client.post("/links", json={"url": "https://example.com/page"}).status_code == 409


def test_path_case_is_significant(client):
    add(client, "https://example.com/Page")
    assert client.post("/links", json={"url": "https://example.com/page"}).status_code == 201


def test_pagination_newest_first(client):
    for index in range(25):
        add(client, f"https://example.com/{index}")

    first_page = client.get("/links", params={"limit": 10}).json()
    assert len(first_page) == 10
    ids = [item["id"] for item in first_page]
    assert ids == sorted(ids, reverse=True)
    assert first_page[0]["url"].endswith("/24")

    second_page = client.get("/links", params={"limit": 10, "offset": 10}).json()
    assert [item["id"] for item in second_page] == list(range(15, 5, -1))
    third_page = client.get("/links", params={"limit": 10, "offset": 20}).json()
    assert [item["id"] for item in third_page] == list(range(5, 0, -1))
    assert client.get("/links", params={"limit": 10, "offset": 30}).json() == []


def test_get_single_and_404(client):
    created = add(client, "https://example.com/one")
    response = client.get(f"/links/{created['id']}")
    assert response.status_code == 200
    assert response.json()["url"] == "https://example.com/one"
    assert client.get("/links/999999").status_code == 404
    assert client.get("/links/0").status_code == 404


def test_delete_then_404(client):
    created = add(client, "https://example.com/delete-me")
    response = client.delete(f"/links/{created['id']}")
    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"/links/{created['id']}").status_code == 404
    assert client.delete(f"/links/{created['id']}").status_code == 404
    assert client.get("/links").json() == []


def test_index_page(client):
    response = client.get("/")
    assert response.status_code == 200
    assert 'id="form"' in response.text
    assert "Link Saver" in response.text