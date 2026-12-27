import hmac
import os
import secrets
from dataclasses import dataclass

from fastapi import Header, HTTPException, Request, Response
from sqlalchemy import select

from app.auth.service import decode_access_token, get_user_by_id
from app.database.models import WorkspaceMembershipModel
from app.database.session import get_session
from app.security.auth import get_configured_admin_keys

ACCESS_COOKIE_NAME = "codedna_access"
REFRESH_COOKIE_NAME = "codedna_refresh"
CSRF_COOKIE_NAME = "codedna_csrf"


def _cookie_secure() -> bool:
    return os.getenv("CODEDNA_COOKIE_SECURE", "false").strip().lower() in {"1", "true", "yes"}


def set_auth_cookies(
    response: Response,
    *,
    access_token: str,
    refresh_token: str,
    csrf_token: str | None = None,
) -> str:
    secure = _cookie_secure()
    csrf = csrf_token or secrets.token_urlsafe(24)

    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=access_token,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
        max_age=15 * 60,
    )
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/auth",
        max_age=7 * 24 * 60 * 60,
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf,
        httponly=False,
        secure=secure,
        samesite="lax",
        path="/",
        max_age=7 * 24 * 60 * 60,
    )
    return csrf


def clear_auth_cookies(response: Response) -> None:
    secure = _cookie_secure()
    response.delete_cookie(
        key=ACCESS_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=secure,
        samesite="lax",
    )
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path="/auth",
        httponly=True,
        secure=secure,
        samesite="lax",
    )
    response.delete_cookie(
        key=CSRF_COOKIE_NAME,
        path="/",
        httponly=False,
        secure=secure,
        samesite="lax",
    )


def verify_csrf_if_cookie_auth(request: Request) -> None:
    """
    Enforce double-submit CSRF protection on state-changing requests authenticated
    via browser cookies.
    """
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    if not request.cookies.get(ACCESS_COOKIE_NAME) and not request.cookies.get(REFRESH_COOKIE_NAME):
        return
    cookie_csrf = request.cookies.get(CSRF_COOKIE_NAME, "")
    header_csrf = request.headers.get("x-csrf-token", "")
    if not cookie_csrf or not header_csrf or not hmac.compare_digest(cookie_csrf, header_csrf):
        raise HTTPException(status_code=403, detail="CSRF token validation failed")


@dataclass(frozen=True)
class ActorContext:
    """
    Unified security context for customer-facing & platform-admin endpoints.

    - Customer session: `is_platform_admin=False`, `workspace_id` and `role` are
      resolved and verified server-side from `workspace_memberships`.
    - Platform admin (`x-admin-key`): `is_platform_admin=True`, `workspace_id=None`.
    """

    user_id: str | None
    email: str | None
    workspace_id: str | None
    role: str
    is_platform_admin: bool


def get_current_user(request: Request) -> dict:
    token = request.cookies.get(ACCESS_COOKIE_NAME)
    if not token:
        auth_header = request.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()

    if not token:
        raise HTTPException(status_code=401, detail="Authentication required")

    try:
        payload = decode_access_token(token)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired session")

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid session token")

    user = get_user_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User account not found")

    return {**user, "token_workspace_id": payload.get("ws")}


def _resolve_membership(user_id: str, workspace_id: str) -> str | None:
    with get_session() as session:
        row = session.execute(
            select(WorkspaceMembershipModel).where(
                WorkspaceMembershipModel.user_id == user_id,
                WorkspaceMembershipModel.workspace_id == workspace_id,
            )
        ).scalar_one_or_none()
        return row.role if row is not None else None


def resolve_actor_context(
    request: Request,
    x_admin_key: str | None = Header(default=None),
    x_workspace_id: str | None = Header(default=None),
) -> ActorContext:
    """
    Resolve either:
      1. Authenticated SaaS user + verified workspace membership, OR
      2. Platform admin via `x-admin-key` (for bootstrap / automated platform tests).
    """
    if x_admin_key is not None:
        configured_keys = get_configured_admin_keys()
        if not configured_keys:
            raise HTTPException(status_code=503, detail="Admin key is not configured")
        if any(hmac.compare_digest(x_admin_key, k) for k in configured_keys):
            return ActorContext(
                user_id=None,
                email=None,
                workspace_id=None,
                role="PLATFORM_ADMIN",
                is_platform_admin=True,
            )
        raise HTTPException(status_code=401, detail="Invalid admin credentials")

    verify_csrf_if_cookie_auth(request)
    user = get_current_user(request)
    target_ws = x_workspace_id or user.get("token_workspace_id")
    if not target_ws:
        raise HTTPException(status_code=400, detail="No active workspace selected")

    role = _resolve_membership(user["id"], target_ws)
    if role is None:
        raise HTTPException(status_code=403, detail="You do not have access to this workspace")

    return ActorContext(
        user_id=user["id"],
        email=user["email"],
        workspace_id=target_ws,
        role=role,
        is_platform_admin=False,
    )


def require_workspace_roles(*allowed_roles: str):
    """Dependency factory enforcing workspace RBAC roles (or platform admin)."""

    def _dependency(
        request: Request,
        x_admin_key: str | None = Header(default=None),
        x_workspace_id: str | None = Header(default=None),
    ) -> ActorContext:
        ctx = resolve_actor_context(
            request=request,
            x_admin_key=x_admin_key,
            x_workspace_id=x_workspace_id,
        )
        if ctx.is_platform_admin:
            return ctx
        if ctx.role not in allowed_roles:
            raise HTTPException(
                status_code=403,
                detail=f"Insufficient workspace permissions (requires {', '.join(allowed_roles)})",
            )
        return ctx

    return _dependency
