"""Initial 6-schema Saitech HIS database schema.

Revision ID: 0001_initial_saitech_his
Revises:
Create Date: 2026-12-03
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

from app.shared import model_registry  # noqa: F401
from app.shared.base_model import Base

revision: str = "0001_initial_saitech_his"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
