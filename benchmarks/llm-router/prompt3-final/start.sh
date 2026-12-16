#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -f .env ]; then
  echo "Create .env from .env.example first. Run python hash_password.py for the password hash." >&2
  exit 1
fi
if [ -x .venv/bin/python ]; then
  PYTHON=.venv/bin/python
else
  PYTHON=python3
fi
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8000}"
exec "$PYTHON" -m uvicorn main:app --host "$HOST" --port "$PORT"