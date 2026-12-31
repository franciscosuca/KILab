import os
import sqlite3
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TEST_PASSWORD = "correct horse battery staple"

from auth import hash_password
from main import app

os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_PASSWORD_HASH"] = hash_password(TEST_PASSWORD)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("BLOG_DB", str(tmp_path / "test.db"))
    with TestClient(app) as test_client:
        yield test_client


def login(client, username="admin", password=TEST_PASSWORD):
    return client.post(
        "/admin/login",
        data={"username": username, "password": password},
        follow_redirects=False,
    )


def seed(title, body):
    from blog import create_post

    return create_post(title, body)


def posts_from_db():
    conn = sqlite3.connect(os.environ["BLOG_DB"])
    conn.row_factory = sqlite3.Row
    try:
        return [
            dict(row)
            for row in conn.execute("SELECT id, title, body FROM posts ORDER BY id")
        ]
    finally:
        conn.close()