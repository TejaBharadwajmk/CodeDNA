"""Initial CodeDNA production schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-18

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0001_initial_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "tasks",
        sa.Column("task_id", sa.String(length=128), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("scopes", sa.Text(), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.String(length=64), nullable=False),
        sa.Column("is_revoked", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("expires_at", sa.String(length=64), nullable=True),
        sa.Column("rotated_at", sa.String(length=64), nullable=True),
    )
    op.create_index("ix_tasks_token_hash", "tasks", ["token_hash"], unique=False)

    op.create_table(
        "notes",
        sa.Column("id", sa.String(length=128), primary_key=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.String(length=64), nullable=False),
    )
    op.create_index("ix_notes_created_at", "notes", ["created_at"], unique=False)

    op.create_table(
        "policies",
        sa.Column("id", sa.String(length=128), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("task_id", sa.String(length=128), nullable=False, server_default="*"),
        sa.Column("tool_name", sa.String(length=128), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("enabled", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("conditions", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.String(length=64), nullable=False),
    )
    op.create_index("ix_policies_task_id", "policies", ["task_id"], unique=False)
    op.create_index("ix_policies_tool_name", "policies", ["tool_name"], unique=False)
    op.create_index("ix_policies_enabled_tool", "policies", ["enabled", "tool_name"], unique=False)
    op.create_index("ix_policies_priority_created", "policies", ["priority", "created_at"], unique=False)

    op.create_table(
        "approvals",
        sa.Column("id", sa.String(length=128), primary_key=True),
        sa.Column(
            "task_id",
            sa.String(length=128),
            sa.ForeignKey("tasks.task_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tool_name", sa.String(length=128), nullable=False),
        sa.Column("arguments_hash", sa.String(length=128), nullable=False),
        sa.Column("arguments_preview", sa.Text(), nullable=False),
        sa.Column(
            "policy_id",
            sa.String(length=128),
            sa.ForeignKey("policies.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.String(length=64), nullable=False),
        sa.Column("decided_at", sa.String(length=64), nullable=True),
        sa.Column("decided_by", sa.String(length=128), nullable=True),
        sa.Column("decision_note", sa.String(length=500), nullable=True),
        sa.Column("used_at", sa.String(length=64), nullable=True),
    )
    op.create_index("ix_approvals_status_expires", "approvals", ["status", "expires_at"], unique=False)
    op.create_index("ix_approvals_task_created", "approvals", ["task_id", "created_at"], unique=False)

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("task_id", sa.String(length=128), nullable=True),
        sa.Column("tool_name", sa.String(length=128), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("policy_id", sa.String(length=128), nullable=True),
        sa.Column("approval_id", sa.String(length=128), nullable=True),
        sa.Column("arguments_preview", sa.Text(), nullable=True),
        sa.Column("prev_hash", sa.String(length=128), nullable=True),
        sa.Column("event_hash", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.String(length=64), nullable=False),
    )
    op.create_index("ix_audit_logs_task_id", "audit_logs", ["task_id"], unique=False)
    op.create_index("ix_audit_logs_tool_name", "audit_logs", ["tool_name"], unique=False)
    op.create_index("ix_audit_logs_decision", "audit_logs", ["decision"], unique=False)
    op.create_index("ix_audit_logs_event_hash", "audit_logs", ["event_hash"], unique=False)
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"], unique=False)
    op.create_index("ix_audit_logs_task_created", "audit_logs", ["task_id", "created_at"], unique=False)
    op.create_index("ix_audit_logs_decision_tool", "audit_logs", ["decision", "tool_name"], unique=False)


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("approvals")
    op.drop_table("policies")
    op.drop_table("notes")
    op.drop_table("tasks")
