"""integrations.transport column

Revision ID: 0005_mcp_transport
Revises: 0004_oauth
Create Date: 2026-04-24
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0005_mcp_transport"
down_revision: Union[str, None] = "0004_oauth"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    transport = sa.Enum("streamable_http", "sse", name="integration_transport")
    transport.create(op.get_bind(), checkfirst=True)

    op.add_column(
        "integrations",
        sa.Column(
            "transport",
            transport,
            nullable=False,
            server_default="streamable_http",
        ),
    )


def downgrade() -> None:
    op.drop_column("integrations", "transport")
    sa.Enum(name="integration_transport").drop(op.get_bind(), checkfirst=True)
