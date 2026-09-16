"""Architecture guard: domain stays free of framework imports (NFR-5.1)."""

from __future__ import annotations

import ast
from pathlib import Path

FORBIDDEN_ROOTS = frozenset(
    {
        "fastapi",
        "pydantic",
        "sqlalchemy",
        "alembic",
        "jwt",
        "pwdlib",
        "redis",
        "httpx",
        "uvicorn",
        # Message brokers / job queues must stay outside the domain package.
        "celery",
        "kombu",
        "kafka",
        "aiokafka",
        "confluent_kafka",
        "pika",
        "aio_pika",
        "dramatiq",
        "rq",
        "huey",
        "nats",
        "pulsar",
    },
)


def test_domain_package_has_no_framework_imports() -> None:
    domain_root = Path(__file__).resolve().parents[2] / "src" / "piggies_vetpharma_track" / "domain"
    offenders: list[str] = []
    for path in domain_root.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name.split(".", maxsplit=1)[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module.split(".", maxsplit=1)[0]]
            for name in names:
                if name in FORBIDDEN_ROOTS:
                    offenders.append(f"{path.name}: import {name}")
    assert offenders == []
