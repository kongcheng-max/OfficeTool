"""Phase 03 Round 2: add entity_types column to knowledge_bases

Revision ID: 004
Revises: 003
Create Date: 2026-06-20
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "knowledge_bases",
        sa.Column("entity_types", sa.JSON(), nullable=True,
                  # Default entity_types — source of truth: settings.default_entity_types
                  server_default=sa.text("""'["person","organization","date","amount","document_id"]'""")),
    )


def downgrade() -> None:
    op.drop_column("knowledge_bases", "entity_types")
