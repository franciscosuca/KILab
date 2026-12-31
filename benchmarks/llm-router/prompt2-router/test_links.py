import pytest
from fastapi.testclient import TestClient

import app as app_module


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "DB_PATH", str(tmp_path / "test.db"))
    with TestClient(app_module.app) as test_client:
        yield test_client


def create_link(client, url, note=""):
    response = client.post("/links", json={"url": url, "note": note})
    assert response.status_code == 201
    return response.json()


def test_create_valid_link(client):
    response = client.post(
        "/links",
        json={"url": "https://example.com/articles", "note": "Interesting article"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["url"] == "https://example.com/articles"
    assert data["note"] == "Interesting article"
    assert isinstance(data["id"], int)


@pytest.mark.parametrize(
    "url",
    [
        "not-a-url",
        "ftp://example.com/file",
        "https://",
        "https://example.com:bad",
    ],
)
def test_invalid_url(client, url):
    response = client.post("/links", json={"url": url, "note": ""})
    assert response.status_code == 400


def test_duplicate_url_is_rejected(client):
    created = create_link(client, "HTTPS://Example.com/path/", "first")
    assert created["url"] == "HTTPS://Example.com/path/"
    response = client.post(
        "/links",
        json={"url": "https://example.com/path", "note": "second"},
    )
    assert response.status_code == 409


def test_pagination_newest_first(client):
    for index in range(3):
        create_link(client, f"https://example.com/{index}", f"note {index}")

    first_page = client.get("/links?limit=2&offset=0").json()
    assert [item["url"] for item in first_page] == [
        "https://example.com/2",
        "https://example.com/1",
    ]

    second_page = client.get("/links?limit=2&offset=2").json()
    assert [item["url"] for item in second_page] == ["https://example.com/0"]

    assert client.get("/links?limit=0").json() == []


def test_delete_then_404(client):
    link = create_link(client, "https://example.com/delete-me")
    response = client.delete(f"/links/{link['id']}")
    assert response.status_code == 204

    assert client.get(f"/links/{link['id']}").status_code == 404
    assert client.delete(f"/links/{link['id']}").status_code == 404


def test_url_too_long(client):
    response = client.post(
        "/links",
        json={"url": "https://example.com/" + "a" * 2000, "note": ""},
    )
    assert response.status_code == 400


def test_note_too_long(client):
    response = client.post(
        "/links",
        json={"url": "https://example.com", "note": "x" * 201},
    )
    assert response.status_code == 400


def test_max_lengths_accepted(client):
    base = "https://example.com/"
    url = base + "a" * (2000 - len(base))
    assert len(url) == 2000

    response = client.post("/links", json={"url": url, "note": "n" * 200})
    assert response.status_code == 201
    assert len(response.json()["url"]) == 2000


def test_get_missing_link_returns_404(client):
    assert client.get("/links/999999").status_code == 404