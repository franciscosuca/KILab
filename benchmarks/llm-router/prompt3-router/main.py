"""Application entry point."""

from __future__ import annotations

import os

import uvicorn
from fastapi import FastAPI

from auth import hash_password
from blog import create_app


def _password_hash() -> str:
    configured_hash = os.getenv("ADMIN_PASSWORD_HASH")
    if configured_hash:
        return configured_hash
    password = os.getenv("ADMIN_PASSWORD")
    if password:
        return hash_password(password)
    raise SystemExit(
        "No admin credential configured.\n"
        "Generate a hash with: python tools/hash_password.py\n"
        "Then set ADMIN_PASSWORD_HASH to the generated hash.\n"
        "You can also set ADMIN_PASSWORD once; it is hashed at startup."
    )


def create_production_app() -> FastAPI:
    return create_app(
        db_path=os.getenv("BLOG_DB", "data/blog.db"),
        admin_username=os.getenv("ADMIN_USERNAME", "admin"),
        admin_password_hash=_password_hash(),
    )


app = create_production_app()


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8000")),
        reload=False,
    )