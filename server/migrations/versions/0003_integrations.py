"""integrations table

Revision ID: 0003_integrations
Revises: 0002_api_tokens
Create Date: 2026-04-23
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0003_integrations"
down_revision: Union[str, None] = "0002_api_tokens"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    auth_type = sa.Enum("none", "api_key", name="integration_auth_type")
    auth_type.create(op.get_bind(), checkfirst=True)

    status = sa.Enum("active", "error", "disabled", name="integration_status")
    status.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "integrations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("server_url", sa.String(length=500), nullable=False),
        sa.Column("auth_type", auth_type, nullable=False),
        sa.Column("auth_ciphertext", sa.Text(), nullable=True),
        sa.Column("status", status, nullable=False),
        sa.Column("status_detail", sa.Text(), nullable=True),
        sa.Column("tools_cache", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("last_tools_fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_integrations_user_id", "integrations", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_integrations_user_id", table_name="integrations")
    op.drop_table("integrations")
    sa.Enum(name="integration_status").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="integration_auth_type").drop(op.get_bind(), checkfirst=True)
