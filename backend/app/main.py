import json
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any


def _load_local_dotenv() -> None:
    """Load backend/.env into os.environ without overwriting existing environment variables."""
    if os.getenv("PYTEST_CURRENT_TEST"):
        return
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and "<REPLACE_WITH_" not in value:
            os.environ.setdefault(key, value)


_load_local_dotenv()

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.approvals import (
    ApprovalConflictError,
    ApprovalDecisionRequest,
    ApprovalNotFoundError,
    ApprovalSecurityError,
    decide_approval,
    get_approval,
    list_approvals,
)
from app.auth import ActorContext, auth_router, require_workspace_roles
from app.auth.service import get_jwt_secret
from app.database.db import (
    check_database_health,
    dispose_all_engines,
    get_audit_logs,
    get_task_public,
    init_db,
    list_tasks,
    verify_audit_chain,
)
from app.gateway.models import TaskCreate, ToolRequest
from app.gateway.proxy import (
    InvalidCredentialsError,
    create_task_record,
    execute_tool_request,
    revoke_task_access,
    rotate_task_token,
)
from app.gateway.registry import list_registered_tools
from app.policy import (
    PolicyCreate,
    PolicyUpdate,
    create_policy,
    delete_policy,
    get_policy,
    list_policies,
    update_policy,
)
from app.security.auth import require_admin
from app.security.rate_limit import enforce_rate_limit
from app.integrations import integrations_router
from app.mcp_server.remote import remote_mcp_asgi, remote_mcp_server
from app.workspaces import workspaces_router

logger = logging.getLogger("codedna.gateway")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
logger.setLevel(os.getenv("CODEDNA_LOG_LEVEL", "INFO").upper())


def _log_json(event: str, **fields: Any) -> None:
    logger.info(json.dumps({"event": event, **fields}, default=str))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    get_jwt_secret()
    init_db()
    _log_json("gateway_startup", status="ready")
    try:
        async with remote_mcp_server.session_manager.run():
            yield
    finally:
        if hasattr(remote_mcp_server.session_manager, "_has_started"):
            remote_mcp_server.session_manager._has_started = False
        dispose_all_engines()
        _log_json("gateway_shutdown", status="stopped")


app = FastAPI(
    title="CodeDNA Gateway",
    description="Zero-trust security gateway for AI agents",
    version="1.1.0",
    lifespan=lifespan,
)

_cors_origins_env = os.getenv(
    "CODEDNA_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
)
_cors_origins = [origin.strip() for origin in _cors_origins_env.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Content-Type",
        "Authorization",
        "x-admin-key",
        "x-codedna-token",
        "x-workspace-id",
        "x-csrf-token",
    ],
)

app.include_router(auth_router)
app.include_router(workspaces_router)
app.include_router(integrations_router)
app.mount("/mcp", remote_mcp_asgi)


@app.middleware("http")
async def enforce_request_size_limit(request: Request, call_next):
    max_bytes = int(os.getenv("CODEDNA_MAX_BODY_BYTES", "1048576"))  # 1 MiB default
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > max_bytes:
                return JSONResponse(
                    status_code=413,
                    content={"detail": f"Request body exceeds maximum size of {max_bytes} bytes"},
                )
        except ValueError:
            return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header"})
    return await call_next(request)


@app.get("/")
async def root() -> dict[str, str]:
    return {
        "project": "CodeDNA",
        "message": "Zero-trust AI Agent Security Gateway",
        "status": "running",
    }


@app.get("/health")
async def health() -> dict[str, str]:
    return {
        "status": "healthy",
        "service": "CodeDNA Gateway",
    }


@app.get("/ready")
async def readiness() -> Any:
    if not check_database_health():
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "database": "unreachable"},
        )
    return {"status": "ready", "database": "connected"}


@app.get("/audit-logs")
async def audit_logs(
    request: Request,
    limit: int = 100,
    offset: int = Query(default=0, ge=0),
    task_id: str | None = Query(default=None),
    decision: str | None = Query(default=None),
    tool_name: str | None = Query(default=None),
    search: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    ctx: ActorContext = Depends(require_workspace_roles("OWNER", "ADMIN", "DEVELOPER", "VIEWER")),
) -> dict[str, Any]:
    enforce_rate_limit(request, bucket="admin_read", default_limit=180)
    if limit < 1 or limit > 500:
        raise HTTPException(
            status_code=400,
            detail="Limit must be between 1 and 500",
        )

    logs = get_audit_logs(
        limit=limit,
        offset=offset,
        task_id=task_id,
        decision=decision,
        tool_name=tool_name,
        search=search,
        date_from=date_from,
        date_to=date_to,
        workspace_id=ctx.workspace_id,
    )
    return {
        "count": len(logs),
        "logs": logs,
    }


@app.get("/audit-logs/verify")
async def audit_logs_verify(
    request: Request,
    _admin: str = Depends(require_admin),
) -> dict[str, Any]:
    enforce_rate_limit(request, bucket="admin_read", default_limit=60)
    return verify_audit_chain()


@app.get("/tasks")
async def get_tasks(
    request: Request,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    ctx: ActorContext = Depends(require_workspace_roles("OWNER", "ADMIN", "DEVELOPER", "VIEWER")),
) -> dict[str, Any]:
    enforce_rate_limit(request, bucket="admin_read", default_limit=180)
    tasks = list_tasks(limit=limit, offset=offset, workspace_id=ctx.workspace_id)
    return {
        "count": len(tasks),
        "tasks": tasks,
    }


@app.get("/tasks/{task_id}")
async def get_single_task(
    request: Request,
    task_id: str,
    ctx: ActorContext = Depends(require_workspace_roles("OWNER", "ADMIN", "DEVELOPER", "VIEWER")),
) -> dict[str, Any]:
    enforce_rate_limit(request, bucket="admin_read", default_limit=180)
    task = get_task_public(task_id, workspace_id=ctx.workspace_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Unknown task identity")
    return task


@app.post("/tasks")
async def create_task(
    request: Request,
    payload: TaskCreate,
    ctx: ActorContext = Depends(require_workspace_roles("OWNER", "ADMIN", "DEVELOPER")),
) -> dict[str, Any]:
    enforce_rate_limit(request, bucket="admin_write", default_limit=60)
    if len(set(payload.scopes)) != len(payload.scopes):
        raise HTTPException(
            status_code=400,
            detail="Duplicate scopes are not allowed",
        )

    return create_task_record(
        payload.name,
        list(payload.scopes),
        expires_in_hours=payload.expires_in_hours,
        workspace_id=ctx.workspace_id,
        description=payload.description,
    )


@app.post("/tasks/{task_id}/revoke")
async def revoke_task(
    request: Request,
    task_id: str,
    ctx: ActorContext = Depends(require_workspace_roles("OWNER", "ADMIN", "DEVELOPER")),
) -> dict[str, Any]:
    enforce_rate_limit(request, bucket="admin_write", default_limit=60)
    try:
        return revoke_task_access(task_id, workspace_id=ctx.workspace_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))


@app.post("/tasks/{task_id}/rotate")
async def rotate_task(
    request: Request,
    task_id: str,
    expires_in_hours: int | None = Query(default=None, ge=1, le=8760),
    ctx: ActorContext = Depends(require_workspace_roles("OWNER", "ADMIN")),
) -> dict[str, Any]:
    enforce_rate_limit(request, bucket="admin_write", default_limit=30)
    try:
        return rotate_task_token(
            task_id,
            expires_in_hours=expires_in_hours,
            workspace_id=ctx.workspace_id,
        )
    except PermissionError as error:
        raise HTTPException(status_code=403, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))


@app.get("/tools")
async def get_tools(
    request: Request,
    _ctx: ActorContext = Depends(require_workspace_roles("OWNER", "ADMIN", "DEVELOPER", "VIEWER")),
) -> dict[str, Any]:
    enforce_rate_limit(request, bucket="admin_read", default_limit=180)
    tools = list_registered_tools()
    return {
        "count": len(tools),
        "tools": tools,
    }


@app.get("/policies")
async def get_policies(
    request: Request,
    enabled_only: bool = Query(default=False),
    limit: int | None = Query(default=None, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    ctx: ActorContext = Depends(require_workspace_roles("OWNER", "ADMIN", "DEVELOPER", "VIEWER")),
) -> dict[str, Any]:
    enforce_rate_limit(request, bucket="admin_read", default_limit=180)
    policies = list_policies(
        enabled_only=enabled_only,
        limit=limit,
        offset=offset,
        workspace_id=ctx.workspace_id,
        filter_workspace=not ctx.is_platform_admin,
    )
    return {
        "count": len(policies),
        "policies": [p.model_dump() for p in policies],
    }


@app.post("/policies", status_code=201)
async def create_policy_endpoint(
    request: Request,
    payload: PolicyCreate,
    ctx: ActorContext = Depends(require_workspace_roles("OWNER", "ADMIN")),
) -> dict[str, Any]:
    enforce_rate_limit(request, bucket="admin_write", default_limit=60)
    policy = create_policy(payload, workspace_id=ctx.workspace_id)
    return policy.model_dump()


@app.get("/policies/{policy_id}")
async def get_policy_endpoint(
    request: Request,
    policy_id: str,
    ctx: ActorContext = Depends(require_workspace_roles("OWNER", "ADMIN", "DEVELOPER", "VIEWER")),
) -> dict[str, Any]:
    enforce_rate_limit(request, bucket="admin_read", default_limit=180)
    policy = get_policy(policy_id, workspace_id=ctx.workspace_id)
    if policy is None:
        raise HTTPException(status_code=404, detail="Unknown policy")
    return policy.model_dump()


@app.patch("/policies/{policy_id}")
async def update_policy_endpoint(
    request: Request,
    policy_id: str,
    payload: PolicyUpdate,
    ctx: ActorContext = Depends(require_workspace_roles("OWNER", "ADMIN")),
) -> dict[str, Any]:
    enforce_rate_limit(request, bucket="admin_write", default_limit=60)
    policy = update_policy(policy_id, payload, workspace_id=ctx.workspace_id)
    if policy is None:
        raise HTTPException(status_code=404, detail="Unknown policy")
    return policy.model_dump()


@app.delete("/policies/{policy_id}")
async def delete_policy_endpoint(
    request: Request,
    policy_id: str,
    ctx: ActorContext = Depends(require_workspace_roles("OWNER", "ADMIN")),
) -> dict[str, Any]:
    enforce_rate_limit(request, bucket="admin_write", default_limit=60)
    deleted = delete_policy(policy_id, workspace_id=ctx.workspace_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Unknown policy")
    return {"deleted": True, "policy_id": policy_id}


@app.get("/approvals")
async def list_approvals_endpoint(
    request: Request,
    status: str | None = Query(default=None),
    task_id: str | None = Query(default=None),
    limit: int = 100,
    offset: int = Query(default=0, ge=0),
    ctx: ActorContext = Depends(require_workspace_roles("OWNER", "ADMIN", "DEVELOPER", "VIEWER")),
) -> dict[str, Any]:
    enforce_rate_limit(request, bucket="admin_read", default_limit=180)
    if limit < 1 or limit > 500:
        raise HTTPException(status_code=400, detail="Limit must be between 1 and 500")
    approvals = list_approvals(
        status=status,
        task_id=task_id,
        limit=limit,
        offset=offset,
        workspace_id=ctx.workspace_id,
    )
    return {
        "count": len(approvals),
        "approvals": [a.model_dump() for a in approvals],
    }


@app.get("/approvals/{approval_id}")
async def get_approval_endpoint(
    request: Request,
    approval_id: str,
    ctx: ActorContext = Depends(require_workspace_roles("OWNER", "ADMIN", "DEVELOPER", "VIEWER")),
) -> dict[str, Any]:
    enforce_rate_limit(request, bucket="admin_read", default_limit=180)
    approval = get_approval(approval_id, workspace_id=ctx.workspace_id)
    if approval is None:
        raise HTTPException(status_code=404, detail="Unknown approval request")
    return approval.model_dump()


@app.post("/approvals/{approval_id}/approve")
async def approve_request_endpoint(
    request: Request,
    approval_id: str,
    payload: ApprovalDecisionRequest | None = None,
    ctx: ActorContext = Depends(require_workspace_roles("OWNER", "ADMIN")),
) -> dict[str, Any]:
    enforce_rate_limit(request, bucket="admin_write", default_limit=60)
    try:
        record = decide_approval(
            approval_id=approval_id,
            approve=True,
            decided_by=ctx.email or ctx.role,
            decision_note=payload.decision_note if payload else None,
            workspace_id=ctx.workspace_id,
        )
        return record.model_dump()
    except ApprovalNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ApprovalConflictError as error:
        raise HTTPException(status_code=409, detail=str(error))


@app.post("/approvals/{approval_id}/reject")
async def reject_request_endpoint(
    request: Request,
    approval_id: str,
    payload: ApprovalDecisionRequest | None = None,
    ctx: ActorContext = Depends(require_workspace_roles("OWNER", "ADMIN")),
) -> dict[str, Any]:
    enforce_rate_limit(request, bucket="admin_write", default_limit=60)
    try:
        record = decide_approval(
            approval_id=approval_id,
            approve=False,
            decided_by=ctx.email or ctx.role,
            decision_note=payload.decision_note if payload else None,
            workspace_id=ctx.workspace_id,
        )
        return record.model_dump()
    except ApprovalNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ApprovalConflictError as error:
        raise HTTPException(status_code=409, detail=str(error))


@app.post("/tools/execute")
async def execute_tool(
    request: Request,
    payload: ToolRequest,
    x_codedna_token: str | None = Header(default=None),
) -> Any:
    enforce_rate_limit(request, bucket="tools_execute", default_limit=120)
    if not x_codedna_token or not x_codedna_token.strip():
        raise HTTPException(
            status_code=401,
            detail="Missing task credentials",
        )

    try:
        outcome = execute_tool_request(
            task_id=payload.task_id,
            token=x_codedna_token,
            tool_name=payload.tool_name,
            arguments=payload.arguments,
            approval_id=payload.approval_id,
        )
        if outcome.get("decision") == "PENDING_APPROVAL":
            return JSONResponse(status_code=202, content=outcome)
        return outcome

    except InvalidCredentialsError as error:
        raise HTTPException(
            status_code=401,
            detail=str(error),
        )

    except ApprovalConflictError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error),
        )

    except (ApprovalSecurityError, PermissionError) as error:
        raise HTTPException(
            status_code=403,
            detail=str(error),
        )

    except KeyError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )
