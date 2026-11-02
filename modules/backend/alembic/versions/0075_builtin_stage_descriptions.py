"""Seed descriptions on built-in production stages.

Revision ID: 0075_builtin_stage_desc
Revises: 0074_builtin_locale_names
Create Date: 2026-11-02 19:30:00.000000

Fills ``description`` for the three seeded stage codes when still empty.
Does not overwrite custom notes.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0075_builtin_stage_desc"
down_revision: str | None = "0074_builtin_locale_names"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DESCRIPTIONS: tuple[tuple[str, str], ...] = (
    (
        "ambos",
        "Aplica a todos los galpones y productos. Úsala cuando el ítem no esté limitado a una etapa.",
    ),
    (
        "ceba",
        "Etapa de engorde o finalización: cerdos en crecimiento hasta el peso de mercado.",
    ),
    (
        "cria",
        "Etapa de cría o maternidad: reproducción, parto y lactancia.",
    ),
)


def upgrade() -> None:
    conn = op.get_bind()
    for code, description in _DESCRIPTIONS:
        conn.execute(
            sa.text(
                """
                UPDATE production_stage
                SET description = :description
                WHERE code = :code AND description IS NULL
                """
            ),
            {"code": code, "description": description},
        )


def downgrade() -> None:
    pass
