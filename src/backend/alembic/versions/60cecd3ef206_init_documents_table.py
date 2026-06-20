"""init: documents table

Revision ID: 60cecd3ef206
Revises:
Create Date: 2026-06-20 11:54:23.062770

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID


# revision identifiers, used by Alembic.
revision: str = '60cecd3ef206'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "documents",
        sa.Column(
            "id",
            UUID(as_uuid=True),
            primary_key=True,
        ),
        sa.Column("filename", sa.String(length=500), nullable=False),
        sa.Column("file_type", sa.String(length=20), nullable=False, index=True),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("minio_path", sa.String(length=1000), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default="pending",
            index=True,
        ),
        sa.Column("progress", sa.Integer(), server_default="0"),
        sa.Column("error_msg", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            onupdate=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_documents_file_type", "documents", ["file_type"]
    )
    op.create_index(
        "ix_documents_status", "documents", ["status"]
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_documents_status")
    op.drop_index("ix_documents_file_type")
    op.drop_table("documents")
