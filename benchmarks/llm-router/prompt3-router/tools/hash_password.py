#!/usr/bin/env python3
"""Print a password hash for ADMIN_PASSWORD_HASH."""

from __future__ import annotations

import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from auth import hash_password


def main() -> None:
    if len(sys.argv) > 1:
        password = sys.argv[1]
    else:
        password = getpass.getpass("Password: ")
        confirmation = getpass.getpass("Confirm password: ")
        if password != confirmation:
            raise SystemExit("Passwords do not match.")
    if not password:
        raise SystemExit("Password must not be empty.")
    print(hash_password(password))


if __name__ == "__main__":
    main()