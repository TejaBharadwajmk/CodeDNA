import json

from sqlalchemy import desc, select

from app.audit.logger import log_event
from app.database.models import WorkspaceIntegrationModel
from app.database.session import get_session
from app.integrations.models import IntegrationPublic


def _to_public(row: WorkspaceIntegrationModel) -> IntegrationPublic:
    return IntegrationPublic(
        id=row.id,
        workspace_id=row.workspace_id,
        provider=row.provider,
        external_account_email=row.external_account_email,
        scopes=json.loads(row.scopes) if row.scopes else [],
        token_expires_at=row.token_expires_at,
        status=row.status,
        created_by_user_id=row.created_by_user_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def list_workspace_integrations(workspace_id: str) -> list[IntegrationPublic]:
    with get_session() as session:
        rows = (
            session.execute(
                select(WorkspaceIntegrationModel)
                .where(WorkspaceIntegrationModel.workspace_id == workspace_id)
                .order_by(desc(WorkspaceIntegrationModel.created_at))
            )
            .scalars()
            .all()
        )
        return [_to_public(row) for row in rows]


def get_workspace_integration(
    integration_id: str,
    workspace_id: str,
) -> IntegrationPublic | None:
    with get_session() as session:
        row = session.execute(
            select(WorkspaceIntegrationModel).where(
                WorkspaceIntegrationModel.id == integration_id,
                WorkspaceIntegrationModel.workspace_id == workspace_id,
            )
        ).scalar_one_or_none()
        return _to_public(row) if row is not None else None


def delete_workspace_integration(
    integration_id: str,
    workspace_id: str,
    actor_label: str,
) -> bool:
    with get_session() as session:
        row = session.execute(
            select(WorkspaceIntegrationModel).where(
                WorkspaceIntegrationModel.id == integration_id,
                WorkspaceIntegrationModel.workspace_id == workspace_id,
            )
        ).scalar_one_or_none()
        if row is None:
            return False
        provider = row.provider
        account_email = row.external_account_email
        session.delete(row)

    decision = "GMAIL_DISCONNECTED" if provider == "gmail" else "ALLOW"
    log_event(
        task_id=None,
        tool_name=f"integration:{provider}:disconnect",
        decision=decision,
        reason=f"Disconnected {provider} integration ({account_email}) by {actor_label}",
        workspace_id=workspace_id,
    )
    return True
