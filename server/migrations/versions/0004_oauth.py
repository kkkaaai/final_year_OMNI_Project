"""oauth columns + oauth_clients + oauth_states

Revision ID: 0004_oauth
Revises: 0003_integrations
Create Date: 2026-04-24
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0004_oauth"
down_revision: Union[str, None] = "0003_integrations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Postgres enums need ALTER TYPE … ADD VALUE in its own statement.
    op.execute("ALTER TYPE integration_auth_type ADD VALUE IF NOT EXISTS 'oauth'")

    op.add_column("integrations", sa.Column("access_token_ciphertext", sa.Text(), nullable=True))
    op.add_column("integrations", sa.Column("refresh_token_ciphertext", sa.Text(), nullable=True))
    op.add_column("integrations", sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "oauth_clients",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("server_url", sa.String(length=500), nullable=False),
        sa.Column("client_id", sa.String(length=500), nullable=False),
        sa.Column("client_secret_ciphertext", sa.Text(), nullable=True),
        sa.Column("authorization_endpoint", sa.String(length=500), nullable=False),
        sa.Column("token_endpoint", sa.String(length=500), nullable=False),
        sa.Column("registration_response", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("server_url", name="uq_oauth_clients_server_url"),
    )

    op.create_table(
        "oauth_states",
        sa.Column("state", sa.String(length=64), primary_key=True),
        sa.Column("integration_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code_verifier", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["integration_id"], ["integrations.id"], ondelete="CASCADE"),
    )


def downgrade() -> None:
    op.drop_table("oauth_states")
    op.drop_table("oauth_clients")
    op.drop_column("integrations", "token_expires_at")
    op.drop_column("integrations", "refresh_token_ciphertext")
    op.drop_column("integrations", "access_token_ciphertext")
    # Postgres can't easily drop an enum value; leave the value in place.
