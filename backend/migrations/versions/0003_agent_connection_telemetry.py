"""Add agent connection telemetry (last_used_at, execution_count)

Revision ID: 0003_agent_connection_telemetry
Revises: 0002_multi_tenant_saas
Create Date: 2026-12-19

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003_agent_connection_telemetry"
down_revision: Union[str, Sequence[str], None] = "0002_multi_tenant_saas"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("tasks") as batch_op:
        batch_op.add_column(sa.Column("last_used_at", sa.String(length=64), nullable=True))
        batch_op.add_column(
            sa.Column("execution_count", sa.Integer(), nullable=False, server_default="0")
        )


def downgrade() -> None:
    with op.batch_alter_table("tasks") as batch_op:
        batch_op.drop_column("execution_count")
        batch_op.drop_column("last_used_at")
