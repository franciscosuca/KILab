import pytest
from fastapi.testclient import TestClient

from app import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("LINK_DB", str(tmp_path / "test.db"))
    with TestClient(app) as test_client:
        yield test_client


def test_create_valid_link(client):
    response = client.post(
        "/links",
        json={"url": "https://example.com/page", "note": "A useful page"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["id"] == 1
    assert body["url"] == "https://example.com/page"
    assert body["note"] == "A useful page"
    assert body["created_at"]


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/file",
        "javascript:alert(1)",
        "not a url",
        "http://",
        "",
    ],
)
def test_reject_invalid_url(client, url):
    response = client.post("/links", json={"url": url, "note": ""})
    assert response.status_code == 400


def test_duplicate_url_rejected_after_normalization(client):
    first = {"url": "http://example.com/path/", "note": "first"}
    assert client.post("/links", json=first).status_code == 201

    second = {"url": "HTTP://EXAMPLE.COM/path", "note": "second"}
    response = client.post("/links", json=second)

    assert response.status_code == 409
    assert len(client.get("/links").json()) == 1

    https_variant = {"url": "https://example.com/path", "note": "different scheme"}
    assert client.post("/links", json=https_variant).status_code == 201


def test_pagination_newest_first(client):
    for i in range(5):
        response = client.post("/links", json={"url": f"https://example.com/{i}", "note": ""})
        assert response.status_code == 201

    page = client.get("/links", params={"limit": 2, "offset": 0}).json()
    assert [item["url"] for item in page] == [
        "https://example.com/4",
        "https://example.com/3",
    ]

    page = client.get("/links", params={"limit": 2, "offset": 2}).json()
    assert [item["url"] for item in page] == [
        "https://example.com/2",
        "https://example.com/1",
    ]

    page = client.get("/links", params={"limit": 2, "offset": 4}).json()
    assert [item["url"] for item in page] == ["https://example.com/0"]

    assert client.get("/links", params={"limit": 2, "offset": 6}).json() == []


def test_delete_then_404(client):
    created = client.post(
        "/links",
        json={"url": "https://example.com/gone", "note": ""},
    ).json()

    assert client.delete(f"/links/{created['id']}").status_code == 204
    assert client.get(f"/links/{created['id']}").status_code == 404
    assert client.delete(f"/links/{created['id']}").status_code == 404


def test_get_single_link_and_404(client):
    created = client.post(
        "/links",
        json={"url": "https://example.com/single", "note": "keep me"},
    ).json()

    response = client.get(f"/links/{created['id']}")
    assert response.status_code == 200
    assert response.json()["url"] == "https://example.com/single"
    assert response.json()["note"] == "keep me"

    assert client.get("/links/999999").status_code == 404


def test_length_limits(client):
    long_url = "https://example.com/" + "a" * 2000
    assert client.post("/links", json={"url": long_url, "note": ""}).status_code == 400
    assert client.post("/links", json={"url": "https://example.com", "note": "b" * 201}).status_code == 400

    response = client.post("/links", json={"url": "https://example.com", "note": "c" * 200})
    assert response.status_code == 201


def test_index_page(client):
    response = client.get("/")
    assert response.status_code == 200
    assert 'id="link-form"' in response.text
    assert 'id="links"' in response.text