"""Multi-tenant SaaS tables and workspace_id isolation columns

Revision ID: 0002_multi_tenant_saas
Revises: 0001_initial_schema
Create Date: 2026-12-18

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_multi_tenant_saas"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=128), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("email_verified", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.String(length=64), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "workspaces",
        sa.Column("id", sa.String(length=128), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column(
            "owner_user_id",
            sa.String(length=128),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("created_at", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.String(length=64), nullable=False),
    )
    op.create_index("ix_workspaces_slug", "workspaces", ["slug"], unique=True)
    op.create_index("ix_workspaces_owner_user_id", "workspaces", ["owner_user_id"], unique=False)

    op.create_table(
        "workspace_memberships",
        sa.Column("id", sa.String(length=128), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.String(length=128),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.String(length=128),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(length=32), nullable=False, server_default="DEVELOPER"),
        sa.Column("created_at", sa.String(length=64), nullable=False),
        sa.UniqueConstraint("workspace_id", "user_id", name="uq_workspace_user"),
    )
    op.create_index("ix_workspace_memberships_workspace_id", "workspace_memberships", ["workspace_id"], unique=False)
    op.create_index("ix_workspace_memberships_user_id", "workspace_memberships", ["user_id"], unique=False)
    op.create_index("ix_memberships_user_workspace", "workspace_memberships", ["user_id", "workspace_id"], unique=False)

    op.create_table(
        "refresh_sessions",
        sa.Column("id", sa.String(length=128), primary_key=True),
        sa.Column(
            "user_id",
            sa.String(length=128),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "active_workspace_id",
            sa.String(length=128),
            sa.ForeignKey("workspaces.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("family_id", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.String(length=64), nullable=False),
        sa.Column("revoked_at", sa.String(length=64), nullable=True),
    )
    op.create_index("ix_refresh_sessions_user_id", "refresh_sessions", ["user_id"], unique=False)
    op.create_index("ix_refresh_sessions_token_hash", "refresh_sessions", ["token_hash"], unique=True)
    op.create_index("ix_refresh_sessions_family_id", "refresh_sessions", ["family_id"], unique=False)
    op.create_index("ix_refresh_user_expires", "refresh_sessions", ["user_id", "expires_at"], unique=False)

    op.create_table(
        "password_reset_tokens",
        sa.Column("id", sa.String(length=128), primary_key=True),
        sa.Column(
            "user_id",
            sa.String(length=128),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.String(length=64), nullable=False),
        sa.Column("used_at", sa.String(length=64), nullable=True),
    )
    op.create_index("ix_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"], unique=False)
    op.create_index("ix_password_reset_tokens_token_hash", "password_reset_tokens", ["token_hash"], unique=True)

    # Add nullable workspace_id & description to existing tables (preserving legacy rows)
    with op.batch_alter_table("tasks") as batch_op:
        batch_op.add_column(sa.Column("workspace_id", sa.String(length=128), nullable=True))
        batch_op.add_column(sa.Column("description", sa.String(length=500), nullable=True))
        batch_op.create_index("ix_tasks_workspace_id", ["workspace_id"], unique=False)
        batch_op.create_index("ix_tasks_workspace_created", ["workspace_id", "created_at"], unique=False)

    with op.batch_alter_table("notes") as batch_op:
        batch_op.add_column(sa.Column("workspace_id", sa.String(length=128), nullable=True))
        batch_op.create_index("ix_notes_workspace_id", ["workspace_id"], unique=False)

    with op.batch_alter_table("policies") as batch_op:
        batch_op.add_column(sa.Column("workspace_id", sa.String(length=128), nullable=True))
        batch_op.create_index("ix_policies_workspace_id", ["workspace_id"], unique=False)
        batch_op.create_index("ix_policies_workspace_enabled", ["workspace_id", "enabled"], unique=False)

    with op.batch_alter_table("approvals") as batch_op:
        batch_op.add_column(sa.Column("workspace_id", sa.String(length=128), nullable=True))
        batch_op.create_index("ix_approvals_workspace_id", ["workspace_id"], unique=False)
        batch_op.create_index("ix_approvals_workspace_status", ["workspace_id", "status"], unique=False)

    with op.batch_alter_table("audit_logs") as batch_op:
        batch_op.add_column(sa.Column("workspace_id", sa.String(length=128), nullable=True))
        batch_op.create_index("ix_audit_logs_workspace_id", ["workspace_id"], unique=False)
        batch_op.create_index("ix_audit_logs_workspace_created", ["workspace_id", "created_at"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("audit_logs") as batch_op:
        batch_op.drop_index("ix_audit_logs_workspace_created")
        batch_op.drop_index("ix_audit_logs_workspace_id")
        batch_op.drop_column("workspace_id")

    with op.batch_alter_table("approvals") as batch_op:
        batch_op.drop_index("ix_approvals_workspace_status")
        batch_op.drop_index("ix_approvals_workspace_id")
        batch_op.drop_column("workspace_id")

    with op.batch_alter_table("policies") as batch_op:
        batch_op.drop_index("ix_policies_workspace_enabled")
        batch_op.drop_index("ix_policies_workspace_id")
        batch_op.drop_column("workspace_id")

    with op.batch_alter_table("notes") as batch_op:
        batch_op.drop_index("ix_notes_workspace_id")
        batch_op.drop_column("workspace_id")

    with op.batch_alter_table("tasks") as batch_op:
        batch_op.drop_index("ix_tasks_workspace_created")
        batch_op.drop_index("ix_tasks_workspace_id")
        batch_op.drop_column("description")
        batch_op.drop_column("workspace_id")

    op.drop_table("password_reset_tokens")
    op.drop_table("refresh_sessions")
    op.drop_table("workspace_memberships")
    op.drop_table("workspaces")
    op.drop_table("users")
