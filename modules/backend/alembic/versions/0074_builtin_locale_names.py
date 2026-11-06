"""Backfill Spanish labels on built-in catalog rows.

Revision ID: 0074_builtin_locale_names
Revises: 0073_uom_name_es
Create Date: 2026-11-02 19:15:00.000000

Sets ``name_es`` for seeded UoM types/units, cleans production-stage English
defaults, and fills Spanish labels on common supplier identifier codes when
still empty. Does not overwrite custom ``name_es`` values.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0074_builtin_locale_names"
down_revision: str | None = "0073_uom_name_es"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_UOM_TYPES: tuple[tuple[str, str], ...] = (
    ("mass", "Masa"),
    ("volume", "Volumen"),
    ("count", "Conteo"),
    ("dose", "Dosis"),
)

_UOM_UNITS: tuple[tuple[str, str], ...] = (
    ("kg", "Kilogramo"),
    ("g", "Gramo"),
    ("mg", "Miligramo"),
    ("L", "Litro"),
    ("ml", "Mililitro"),
    ("ea", "Unidad"),
    ("dose", "Dosis"),
    ("doses", "Dosis"),
)

_IDENTIFIER_TYPES: tuple[tuple[str, str], ...] = (
    ("NIT", "Identificación tributaria"),
    ("NITCO", "NIT con dígito de verificación"),
)


def upgrade() -> None:
    conn = op.get_bind()
    for code, name_es in _UOM_TYPES:
        conn.execute(
            sa.text(
                """
                UPDATE uom_type
                SET name_es = :name_es
                WHERE code = :code AND name_es IS NULL
                """
            ),
            {"code": code, "name_es": name_es},
        )
    for code, name_es in _UOM_UNITS:
        conn.execute(
            sa.text(
                """
                UPDATE uom_unit
                SET name_es = :name_es
                WHERE code = :code AND name_es IS NULL
                """
            ),
            {"code": code, "name_es": name_es},
        )
    for code, name, name_es in (
        ("ambos", "Both", "Ambos"),
        ("ceba", "Finishing", "Ceba"),
        ("cria", "Breeding", "Cría"),
    ):
        conn.execute(
            sa.text(
                """
                UPDATE production_stage
                SET
                  name = CASE
                    WHEN name IN ('Ambos (both)', 'Ambos', 'Ceba', 'Cria', 'Cría', :name)
                      OR name_es IS NULL
                    THEN :name
                    ELSE name
                  END,
                  name_es = COALESCE(name_es, :name_es)
                WHERE code = :code
                """
            ),
            {"code": code, "name": name, "name_es": name_es},
        )
    # Always normalize the three built-in codes to bilingual defaults when still
    # on the original seed labels (or missing Spanish).
    conn.execute(
        sa.text(
            """
            UPDATE production_stage SET name = 'Both', name_es = 'Ambos'
            WHERE code = 'ambos'
              AND (name IN ('Ambos (both)', 'Ambos', 'Both') OR name_es IS NULL OR name_es = 'Ambos')
            """
        )
    )
    conn.execute(
        sa.text(
            """
            UPDATE production_stage SET name = 'Finishing', name_es = 'Ceba'
            WHERE code = 'ceba'
              AND (name IN ('Ceba', 'Finishing') OR name_es IS NULL OR name_es = 'Ceba')
            """
        )
    )
    conn.execute(
        sa.text(
            """
            UPDATE production_stage SET name = 'Breeding', name_es = 'Cría'
            WHERE code = 'cria'
              AND (name IN ('Cria', 'Cría', 'Breeding') OR name_es IS NULL OR name_es IN ('Cria', 'Cría'))
            """
        )
    )
    for code, name_es in _IDENTIFIER_TYPES:
        conn.execute(
            sa.text(
                """
                UPDATE supplier_identifier_type
                SET name_es = :name_es
                WHERE code = :code AND name_es IS NULL
                """
            ),
            {"code": code, "name_es": name_es},
        )


def downgrade() -> None:
    # Data-only forward fill; leave labels in place on downgrade.
    pass
