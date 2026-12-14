"""Tests for the link saver API."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app


@pytest.fixture(autouse=True)
def _reset_db():
    """Recreate the DB file before each test."""
    db = Path("links.db")
    if db.exists():
        db.unlink()

    from importlib import reload

    reload(app)
    yield


# ── Tests ─────────────────────────────────────────────────────────────────

def test_valid_link_creation():
    """POST /links with valid data returns 201 and persists."""
    client = TestClient(app.app)
    resp = client.post(
        "/links", json={"url": "https://example.com/foo", "note": "Test note"}
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["note"] == "Test note"
    assert "id" in data
    assert data["url"] == "https://example.com/foo"


def test_invalid_url_rejected():
    """Non-HTTP(S) URLs are rejected."""
    client = TestClient(app.app)
    resp = client.post("/links", json={"url": "ftp://example.com/bar"})
    assert resp.status_code == 422


def test_duplicate_url_returns_409():
    """The same canonical URL is rejected on second insert."""
    client = TestClient(app.app)

    resp1 = client.post(
        "/links", json={"url": "https://EXAMPLE.COM/foo/"}
    )
    assert resp1.status_code == 201

    # Second insert (same scheme + path, different host case)
    resp2 = client.post(
        "/links", json={"url": "https://example.com/foo/"}
    )
    assert resp2.status_code == 409


def test_pagination():
    """GET /links respects limit and offset."""
    client = TestClient(app.app)
    for i in range(15):
        client.post("/links", json={"url": f"https://example.com/{i}"})

    resp = client.get("/links", params={"limit": 2, "offset": 0})
    assert len(resp.json()) == 2

    resp2 = client.get("/links", params={"limit": 2, "offset": 1})
    assert len(resp2.json()) == 2


def test_delete_returns_204_then_404():
    """Deleting a link returns 204, next GET returns 404."""
    client = TestClient(app.app)

    resp = client.post(
        "/links", json={"url": "https://example.com/after"}
    )
    link_id = resp.json()["id"]
    assert resp.status_code == 201

    resp2 = client.delete(f"/links/{link_id}")
    assert resp2.status_code == 204

    resp3 = client.get(f"/links/{link_id}")
    assert resp3.status_code == 404


def test_delete_nonexistent_404():
    """Deleting an unknown ID returns 404."""
    client = TestClient(app.app)
    resp = client.delete("/links/aaaa-bbbb-cccc")
    assert resp.status_code == 404


def test_get_link_404():
    """Non-existent ID returns 404."""
    client = TestClient(app.app)
    resp = client.get("/links/nonexistent")
    assert resp.status_code == 404
