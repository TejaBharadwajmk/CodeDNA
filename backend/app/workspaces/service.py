import re
import secrets
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import select

from app.database.models import (
    UserModel,
    WorkspaceMembershipModel,
    WorkspaceModel,
)
from app.database.session import get_session


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "workspace"
    return f"{base[:48]}-{secrets.token_hex(3)}"


def get_membership_role(user_id: str, workspace_id: str) -> str | None:
    with get_session() as session:
        row = session.execute(
            select(WorkspaceMembershipModel).where(
                WorkspaceMembershipModel.user_id == user_id,
                WorkspaceMembershipModel.workspace_id == workspace_id,
            )
        ).scalar_one_or_none()
        return row.role if row is not None else None


def create_workspace(owner_user_id: str, name: str) -> dict:
    cleaned = name.strip()
    if not cleaned:
        raise ValueError("Workspace name is required")
    now = datetime.now(timezone.utc).isoformat()
    ws_id = str(uuid4())
    slug = _slugify(cleaned)

    with get_session() as session:
        session.add(
            WorkspaceModel(
                id=ws_id,
                name=cleaned,
                slug=slug,
                owner_user_id=owner_user_id,
                created_at=now,
                updated_at=now,
            )
        )
        session.add(
            WorkspaceMembershipModel(
                id=str(uuid4()),
                workspace_id=ws_id,
                user_id=owner_user_id,
                role="OWNER",
                created_at=now,
            )
        )

    return {
        "id": ws_id,
        "name": cleaned,
        "slug": slug,
        "role": "OWNER",
        "owner_user_id": owner_user_id,
        "created_at": now,
    }


def update_workspace_name(workspace_id: str, name: str) -> dict | None:
    cleaned = name.strip()
    if not cleaned:
        raise ValueError("Workspace name is required")
    now = datetime.now(timezone.utc).isoformat()
    with get_session() as session:
        ws = session.get(WorkspaceModel, workspace_id)
        if ws is None:
            return None
        ws.name = cleaned
        ws.updated_at = now
        return {
            "id": ws.id,
            "name": ws.name,
            "slug": ws.slug,
            "owner_user_id": ws.owner_user_id,
            "created_at": ws.created_at,
            "updated_at": ws.updated_at,
        }


def delete_workspace(workspace_id: str, confirm_name: str) -> bool:
    with get_session() as session:
        ws = session.get(WorkspaceModel, workspace_id)
        if ws is None:
            return False
        if ws.name != confirm_name.strip():
            raise ValueError("Confirmation name does not match workspace name")
        session.delete(ws)
        return True


def list_workspace_members(workspace_id: str) -> list[dict]:
    with get_session() as session:
        rows = session.execute(
            select(WorkspaceMembershipModel, UserModel)
            .join(UserModel, UserModel.id == WorkspaceMembershipModel.user_id)
            .where(WorkspaceMembershipModel.workspace_id == workspace_id)
            .order_by(WorkspaceMembershipModel.created_at.asc())
        ).all()

    return [
        {
            "membership_id": m.id,
            "user_id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "role": m.role,
            "created_at": m.created_at,
        }
        for m, u in rows
    ]


def add_workspace_member(workspace_id: str, email: str, role: str) -> dict:
    norm_email = email.strip().lower()
    now = datetime.now(timezone.utc).isoformat()

    with get_session() as session:
        user = session.execute(
            select(UserModel).where(UserModel.email == norm_email)
        ).scalar_one_or_none()
        if user is None:
            raise LookupError("No registered user found with that email")

        existing = session.execute(
            select(WorkspaceMembershipModel).where(
                WorkspaceMembershipModel.workspace_id == workspace_id,
                WorkspaceMembershipModel.user_id == user.id,
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise ValueError("User is already a member of this workspace")

        if role == "OWNER":
            raise ValueError("Cannot assign OWNER role directly; transfer ownership explicitly")

        membership_id = str(uuid4())
        session.add(
            WorkspaceMembershipModel(
                id=membership_id,
                workspace_id=workspace_id,
                user_id=user.id,
                role=role,
                created_at=now,
            )
        )
        return {
            "membership_id": membership_id,
            "user_id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": role,
            "created_at": now,
        }


def update_workspace_member_role(
    workspace_id: str, target_user_id: str, new_role: str
) -> dict:
    with get_session() as session:
        membership = session.execute(
            select(WorkspaceMembershipModel).where(
                WorkspaceMembershipModel.workspace_id == workspace_id,
                WorkspaceMembershipModel.user_id == target_user_id,
            )
        ).scalar_one_or_none()
        if membership is None:
            raise LookupError("Member not found in this workspace")

        if membership.role == "OWNER" and new_role != "OWNER":
            raise ValueError("Cannot demote the workspace OWNER")

        if new_role == "OWNER" and membership.role != "OWNER":
            raise ValueError("Cannot promote to OWNER via role update")

        membership.role = new_role
        user = session.get(UserModel, target_user_id)
        return {
            "membership_id": membership.id,
            "user_id": target_user_id,
            "email": user.email if user else "",
            "full_name": user.full_name if user else "",
            "role": membership.role,
            "created_at": membership.created_at,
        }


def remove_workspace_member(workspace_id: str, target_user_id: str) -> None:
    with get_session() as session:
        membership = session.execute(
            select(WorkspaceMembershipModel).where(
                WorkspaceMembershipModel.workspace_id == workspace_id,
                WorkspaceMembershipModel.user_id == target_user_id,
            )
        ).scalar_one_or_none()
        if membership is None:
            raise LookupError("Member not found in this workspace")
        if membership.role == "OWNER":
            raise ValueError("Cannot remove the workspace OWNER")
        session.delete(membership)
