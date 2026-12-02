"""Campos de personalización visual de la organización.

Revision ID: 0003_organization_customization
Revises: 0002_planning_and_solver
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_organization_customization"
down_revision: str | None = "0002_planning_and_solver"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("organizations", sa.Column("subtitle", sa.String(length=160), nullable=True))
    op.add_column(
        "organizations",
        sa.Column(
            "brand_color",
            sa.String(length=16),
            server_default="#4F46E5",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("organizations", "brand_color")
    op.drop_column("organizations", "subtitle")
