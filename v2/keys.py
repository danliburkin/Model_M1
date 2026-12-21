"""Read a key or a user agent from the environment. main() loads dotenv first."""

from __future__ import annotations

import os


def read(name: str) -> str:
    """The environment value, or an empty string when the name is unset."""
    return os.environ.get(name, "")
