"""Add workspace_integrations table for Integration Hub

Revision ID: 0004_workspace_integrations
Revises: 0003_agent_connection_telemetry
Create Date: 2026-12-20

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0004_workspace_integrations"
down_revision: Union[str, Sequence[str], None] = "0003_agent_connection_telemetry"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "workspace_integrations",
        sa.Column("id", sa.String(length=128), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.String(length=128),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("external_account_email", sa.String(length=255), nullable=False),
        sa.Column("encrypted_access_token", sa.Text(), nullable=False),
        sa.Column("encrypted_refresh_token", sa.Text(), nullable=True),
        sa.Column("scopes", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("token_expires_at", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
        sa.Column(
            "created_by_user_id",
            sa.String(length=128),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.String(length=64), nullable=False),
        sa.UniqueConstraint("workspace_id", "provider", "external_account_email", name="uq_ws_provider_email"),
    )
    op.create_index("ix_workspace_integrations_workspace_id", "workspace_integrations", ["workspace_id"], unique=False)
    op.create_index("ix_integrations_ws_provider", "workspace_integrations", ["workspace_id", "provider"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_integrations_ws_provider", table_name="workspace_integrations")
    op.drop_index("ix_workspace_integrations_workspace_id", table_name="workspace_integrations")
    op.drop_table("workspace_integrations")
