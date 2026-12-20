from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse

from app.auth import ActorContext, require_workspace_roles
from app.integrations.gmail_oauth import (
    OAuthConfigError,
    OAuthFlowError,
    complete_gmail_oauth,
    start_gmail_oauth,
)
from app.integrations.service import (
    delete_workspace_integration,
    get_workspace_integration,
    list_workspace_integrations,
)
from app.security.crypto import EncryptionConfigError
from app.security.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/integrations", tags=["Integrations"])


@router.get("/gmail/connect")
async def gmail_connect_endpoint(
    request: Request,
    ctx: ActorContext = Depends(require_workspace_roles("OWNER", "ADMIN")),
) -> RedirectResponse:
    enforce_rate_limit(request, bucket="admin_write", default_limit=30)
    if not ctx.workspace_id or not ctx.user_id:
        raise HTTPException(status_code=400, detail="Authenticated user and workspace context required")
    try:
        auth_url = start_gmail_oauth(
            user_id=ctx.user_id,
            workspace_id=ctx.workspace_id,
            actor_label=ctx.email or ctx.role,
        )
    except (OAuthConfigError, EncryptionConfigError) as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return RedirectResponse(url=auth_url, status_code=302)


@router.get("/gmail/callback")
async def gmail_callback_endpoint(
    request: Request,
    state: str | None = Query(default=None),
    code: str | None = Query(default=None),
    error: str | None = Query(default=None),
) -> dict[str, Any]:
    enforce_rate_limit(request, bucket="oauth_callback", default_limit=30)
    try:
        integration = complete_gmail_oauth(state=state, code=code, error=error)
    except (OAuthConfigError, EncryptionConfigError) as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except OAuthFlowError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return {
        "status": "connected",
        "integration": integration.model_dump(),
    }


@router.get("")
async def list_integrations_endpoint(
    request: Request,
    ctx: ActorContext = Depends(require_workspace_roles("OWNER", "ADMIN")),
) -> dict[str, Any]:
    enforce_rate_limit(request, bucket="admin_read", default_limit=180)
    if not ctx.workspace_id:
        raise HTTPException(status_code=400, detail="Workspace context is required")
    items = list_workspace_integrations(ctx.workspace_id)
    return {
        "count": len(items),
        "integrations": [item.model_dump() for item in items],
    }


@router.get("/{integration_id}")
async def get_integration_endpoint(
    integration_id: str,
    request: Request,
    ctx: ActorContext = Depends(require_workspace_roles("OWNER", "ADMIN")),
) -> dict[str, Any]:
    enforce_rate_limit(request, bucket="admin_read", default_limit=180)
    if not ctx.workspace_id:
        raise HTTPException(status_code=400, detail="Workspace context is required")
    item = get_workspace_integration(integration_id, ctx.workspace_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Integration not found")
    return item.model_dump()


@router.delete("/{integration_id}")
async def delete_integration_endpoint(
    integration_id: str,
    request: Request,
    ctx: ActorContext = Depends(require_workspace_roles("OWNER", "ADMIN")),
) -> dict[str, Any]:
    enforce_rate_limit(request, bucket="admin_write", default_limit=60)
    if not ctx.workspace_id:
        raise HTTPException(status_code=400, detail="Workspace context is required")
    deleted = delete_workspace_integration(
        integration_id=integration_id,
        workspace_id=ctx.workspace_id,
        actor_label=ctx.email or ctx.role,
    )
    if not deleted:
        raise HTTPException(status_code=404, detail="Integration not found")
    return {"deleted": True, "integration_id": integration_id}
