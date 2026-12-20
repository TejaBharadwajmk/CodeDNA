import hashlib
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import select, update

from app.database.models import (
    PasswordResetTokenModel,
    RefreshSessionModel,
    UserModel,
    WorkspaceMembershipModel,
    WorkspaceModel,
)
from app.database.session import get_session, is_sqlite_url

_password_hasher = PasswordHasher()

ACCESS_TOKEN_TTL_MINUTES = 15
REFRESH_TOKEN_TTL_DAYS = 7
RESET_TOKEN_TTL_MINUTES = 30

# Ephemeral fallback secret for local dev/test when CODEDNA_JWT_SECRET is unset
_EPHEMERAL_DEV_SECRET = secrets.token_urlsafe(32)


def get_jwt_secret() -> str:
    configured = os.getenv("CODEDNA_JWT_SECRET", "").strip()
    if configured:
        return configured
    if not is_sqlite_url():
        raise RuntimeError(
            "CODEDNA_JWT_SECRET must be configured in production (non-SQLite) deployments"
        )
    return _EPHEMERAL_DEV_SECRET


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _normalize_email(email: str) -> str:
    cleaned = email.strip().lower()
    if "@" not in cleaned or "." not in cleaned.split("@", 1)[1]:
        raise ValueError("Invalid email address")
    return cleaned


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "workspace"
    return f"{base[:48]}-{secrets.token_hex(3)}"


def create_access_token(user_id: str, email: str, active_workspace_id: str | None) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "ws": active_workspace_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ACCESS_TOKEN_TTL_MINUTES)).timestamp()),
        "type": "access",
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm="HS256")


def decode_access_token(token: str) -> dict:
    return jwt.decode(token, get_jwt_secret(), algorithms=["HS256"])


def list_user_workspaces(user_id: str) -> list[dict]:
    with get_session() as session:
        rows = session.execute(
            select(WorkspaceModel, WorkspaceMembershipModel.role)
            .join(
                WorkspaceMembershipModel,
                WorkspaceMembershipModel.workspace_id == WorkspaceModel.id,
            )
            .where(WorkspaceMembershipModel.user_id == user_id)
            .order_by(WorkspaceModel.created_at.asc())
        ).all()

    return [
        {
            "id": ws.id,
            "name": ws.name,
            "slug": ws.slug,
            "role": role,
            "owner_user_id": ws.owner_user_id,
            "created_at": ws.created_at,
        }
        for ws, role in rows
    ]


def register_user(
    *,
    email: str,
    full_name: str,
    password: str,
    workspace_name: str | None = None,
) -> dict:
    norm_email = _normalize_email(email)
    cleaned_name = full_name.strip()
    if not cleaned_name:
        raise ValueError("Full name is required")

    now = datetime.now(timezone.utc).isoformat()
    user_id = str(uuid4())
    ws_id = str(uuid4())
    ws_title = (workspace_name or f"{cleaned_name}'s Workspace").strip()
    ws_slug = _slugify(ws_title)

    with get_session() as session:
        existing = session.execute(
            select(UserModel).where(UserModel.email == norm_email)
        ).scalar_one_or_none()
        if existing is not None:
            raise ValueError("An account with this email already exists")

        session.add(
            UserModel(
                id=user_id,
                email=norm_email,
                full_name=cleaned_name,
                password_hash=hash_password(password),
                email_verified=0,
                is_active=1,
                created_at=now,
                updated_at=now,
            )
        )
        session.flush()
        session.add(
            WorkspaceModel(
                id=ws_id,
                name=ws_title,
                slug=ws_slug,
                owner_user_id=user_id,
                created_at=now,
                updated_at=now,
            )
        )
        session.flush()
        session.add(
            WorkspaceMembershipModel(
                id=str(uuid4()),
                workspace_id=ws_id,
                user_id=user_id,
                role="OWNER",
                created_at=now,
            )
        )

    return {
        "id": user_id,
        "email": norm_email,
        "full_name": cleaned_name,
        "email_verified": False,
        "created_at": now,
        "default_workspace_id": ws_id,
    }


def authenticate_user(email: str, password: str) -> dict | None:
    try:
        norm_email = _normalize_email(email)
    except ValueError:
        return None

    with get_session() as session:
        user = session.execute(
            select(UserModel).where(UserModel.email == norm_email)
        ).scalar_one_or_none()
        if user is None or not bool(user.is_active):
            return None
        if not verify_password(password, user.password_hash):
            return None
        return {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "email_verified": bool(user.email_verified),
            "created_at": user.created_at,
        }


def get_user_by_id(user_id: str) -> dict | None:
    with get_session() as session:
        user = session.get(UserModel, user_id)
        if user is None or not bool(user.is_active):
            return None
        return {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "email_verified": bool(user.email_verified),
            "created_at": user.created_at,
        }


def create_refresh_session(
    *,
    user_id: str,
    active_workspace_id: str | None,
    family_id: str | None = None,
) -> tuple[str, str]:
    raw_refresh = secrets.token_urlsafe(48)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=REFRESH_TOKEN_TTL_DAYS)
    fam = family_id or str(uuid4())

    with get_session() as session:
        session.add(
            RefreshSessionModel(
                id=str(uuid4()),
                user_id=user_id,
                active_workspace_id=active_workspace_id,
                token_hash=hash_token(raw_refresh),
                family_id=fam,
                created_at=now.isoformat(),
                expires_at=expires_at.isoformat(),
                revoked_at=None,
            )
        )
    return raw_refresh, fam


def rotate_refresh_session(raw_refresh_token: str) -> tuple[dict, str, str | None]:
    """
    Validate and rotate a refresh token.
    If an already-revoked refresh token is reused, revoke the entire token family.
    """
    now_iso = datetime.now(timezone.utc).isoformat()
    token_digest = hash_token(raw_refresh_token)

    with get_session() as session:
        row = session.execute(
            select(RefreshSessionModel).where(RefreshSessionModel.token_hash == token_digest)
        ).scalar_one_or_none()
        if row is None:
            raise PermissionError("Invalid refresh session")

        if row.revoked_at is not None:
            # Reuse of rotated/revoked token -> revoke entire family
            session.execute(
                update(RefreshSessionModel)
                .where(RefreshSessionModel.family_id == row.family_id)
                .where(RefreshSessionModel.revoked_at.is_(None))
                .values(revoked_at=now_iso)
            )
            raise PermissionError("Refresh token reuse detected; session family revoked")

        if row.expires_at <= now_iso:
            row.revoked_at = now_iso
            raise PermissionError("Refresh session expired")

        user = session.get(UserModel, row.user_id)
        if user is None or not bool(user.is_active):
            row.revoked_at = now_iso
            raise PermissionError("User account is inactive")

        # Revoke current refresh token and issue replacement in same family
        row.revoked_at = now_iso
        user_dict = {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "email_verified": bool(user.email_verified),
            "created_at": user.created_at,
        }
        active_ws = row.active_workspace_id
        family_id = row.family_id

    new_refresh, _ = create_refresh_session(
        user_id=user_dict["id"],
        active_workspace_id=active_ws,
        family_id=family_id,
    )
    return user_dict, new_refresh, active_ws


def revoke_refresh_session(raw_refresh_token: str | None) -> None:
    if not raw_refresh_token:
        return
    now_iso = datetime.now(timezone.utc).isoformat()
    digest = hash_token(raw_refresh_token)
    with get_session() as session:
        session.execute(
            update(RefreshSessionModel)
            .where(RefreshSessionModel.token_hash == digest)
            .where(RefreshSessionModel.revoked_at.is_(None))
            .values(revoked_at=now_iso)
        )


def set_session_active_workspace(raw_refresh_token: str | None, workspace_id: str) -> None:
    if not raw_refresh_token:
        return
    digest = hash_token(raw_refresh_token)
    with get_session() as session:
        session.execute(
            update(RefreshSessionModel)
            .where(RefreshSessionModel.token_hash == digest)
            .where(RefreshSessionModel.revoked_at.is_(None))
            .values(active_workspace_id=workspace_id)
        )


def create_password_reset_token(email: str) -> str | None:
    """Create a single-use expiring password reset token if the email exists."""
    try:
        norm_email = _normalize_email(email)
    except ValueError:
        return None

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=RESET_TOKEN_TTL_MINUTES)
    raw_token = secrets.token_urlsafe(32)

    with get_session() as session:
        user = session.execute(
            select(UserModel).where(UserModel.email == norm_email)
        ).scalar_one_or_none()
        if user is None or not bool(user.is_active):
            return None

        session.add(
            PasswordResetTokenModel(
                id=str(uuid4()),
                user_id=user.id,
                token_hash=hash_token(raw_token),
                created_at=now.isoformat(),
                expires_at=expires_at.isoformat(),
                used_at=None,
            )
        )
    return raw_token


def reset_password_with_token(raw_token: str, new_password: str) -> bool:
    now_iso = datetime.now(timezone.utc).isoformat()
    digest = hash_token(raw_token)

    with get_session() as session:
        row = session.execute(
            select(PasswordResetTokenModel).where(PasswordResetTokenModel.token_hash == digest)
        ).scalar_one_or_none()
        if row is None or row.used_at is not None or row.expires_at <= now_iso:
            return False

        user = session.get(UserModel, row.user_id)
        if user is None or not bool(user.is_active):
            return False

        row.used_at = now_iso
        user.password_hash = hash_password(new_password)
        user.updated_at = now_iso

        # Revoke all active refresh sessions for this user on password reset
        session.execute(
            update(RefreshSessionModel)
            .where(RefreshSessionModel.user_id == user.id)
            .where(RefreshSessionModel.revoked_at.is_(None))
            .values(revoked_at=now_iso)
        )
    return True
