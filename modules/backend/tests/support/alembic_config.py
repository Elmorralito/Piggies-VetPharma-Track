"""Helpers for running Alembic against Testcontainers PostgreSQL."""

from __future__ import annotations

from pathlib import Path

from alembic.config import Config

BACKEND_ROOT = Path(__file__).resolve().parents[2]
ALEMBIC_INI = BACKEND_ROOT / "alembic.ini"
ALEMBIC_SCRIPT_LOCATION = BACKEND_ROOT / "alembic"


def psycopg_url(raw_url: str) -> str:
    """Normalize Testcontainers URL to the psycopg v3 SQLAlchemy dialect."""
    return raw_url.replace("postgresql+psycopg2://", "postgresql+psycopg://").replace(
        "postgresql://",
        "postgresql+psycopg://",
    )


def make_alembic_config(database_url: str) -> Config:
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("script_location", str(ALEMBIC_SCRIPT_LOCATION))
    cfg.set_main_option("sqlalchemy.url", database_url)
    cfg.set_main_option("prepend_sys_path", str(BACKEND_ROOT / "src"))
    return cfg
