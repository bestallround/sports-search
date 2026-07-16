"""Elastic Beanstalk / production ASGI entrypoint."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from sports_search.main import app  # noqa: F401

__all__ = ["app"]
