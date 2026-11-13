#!/usr/bin/env python3
"""Load the Phase 6 Insights story tenant into a developer database.

The same builder backs ``tests/api/test_insights_stories.py``. Re-running against a
slug that already exists stops, so the figures stay the ones the test asserts.

Usage (from the repo root)::

    DATABASE_URL=postgresql+psycopg://piggies:piggies@localhost:5432/piggies \\
      python3 utils/seed_insights_stories.py --slug insights-stories

Both users sign in with the password in ``support.insights_world.PASSWORD``.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "modules" / "backend" / "src"), str(ROOT / "modules" / "backend" / "tests")]

from support.insights_stories import build_stories  # noqa: E402  # pylint: disable=wrong-import-position


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slug", default="insights-stories")
    args = parser.parse_args()
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL is required")
    engine = create_engine(url)
    with engine.connect() as conn:
        existing = conn.execute(text("SELECT id FROM tenant WHERE slug = :s"), {"s": args.slug}).one_or_none()
    if existing is not None:
        raise SystemExit(f"tenant '{args.slug}' already exists — pick another --slug")
    build_stories(engine, slug=args.slug)
    print(f"seeded {args.slug}")
    print(f"director-tenant@{args.slug}.test  (tenant scope)")
    print(f"restricted@{args.slug}.test       (South barn 2, medical only)")


if __name__ == "__main__":
    main()
