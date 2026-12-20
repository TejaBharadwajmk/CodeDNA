import contextvars
import hashlib
import json
import os
from datetime import datetime, timezone
from typing import Any

from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import CallToolResult

from app.approvals.service import ApprovalConflictError, ApprovalSecurityError
from app.audit.logger import log_event
from app.database.db import get_task_by_token_hash
from app.gateway.proxy import InvalidCredentialsError, execute_tool_request
from app.mcp_server.config import MCPServerConfig
from app.mcp_server.server import _error_result, _format_gateway_outcome
from app.security.rate_limit import rate_limiter

# Request-scoped (task_id, raw_token) bound per HTTP request and always reset in finally
_REMOTE_MCP_CONTEXT: contextvars.ContextVar[tuple[str, str] | None] = contextvars.ContextVar(
    "codedna_remote_mcp_context", default=None
)


def get_remote_mcp_context() -> tuple[str, str] | None:
    """Return the current request's (task_id, raw_token) ContextVar."""
    return _REMOTE_MCP_CONTEXT.get()


def _invoke_remote_gateway(
    tool_name: str,
    arguments: dict[str, Any],
    approval_id: str | None = None,
) -> CallToolResult:
    ctx = _REMOTE_MCP_CONTEXT.get()
    if ctx is None:
        return _error_result(
            tool_name=tool_name,
            status="UNAUTHORIZED",
            error_type="MissingCredentials",
            message="Missing authenticated remote MCP request context.",
        )

    task_id, token = ctx
    try:
        outcome = execute_tool_request(
            task_id=task_id,
            token=token,
            tool_name=tool_name,
            arguments=arguments,
            approval_id=approval_id,
        )
        return _format_gateway_outcome(tool_name, outcome)
    except InvalidCredentialsError as exc:
        return _error_result(
            tool_name=tool_name,
            status="UNAUTHORIZED",
            error_type="AuthenticationError",
            message=str(exc),
        )
    except ApprovalConflictError as exc:
        return _error_result(
            tool_name=tool_name,
            status="CONFLICT",
            error_type="ApprovalConflictError",
            message=str(exc),
        )
    except (ApprovalSecurityError, PermissionError) as exc:
        return _error_result(
            tool_name=tool_name,
            status="BLOCKED",
            error_type="AuthorizationError",
            message=str(exc),
        )
    except (ValueError, KeyError) as exc:
        return _error_result(
            tool_name=tool_name,
            status="BLOCKED",
            error_type="ValidationError",
            message=str(exc),
        )


def _parse_csv_env(name: str, defaults: list[str]) -> list[str]:
    raw = os.getenv(name, "").strip()
    if not raw:
        return defaults
    values = [item.strip() for item in raw.split(",") if item.strip()]
    return [v for v in values if v != "*"] or defaults


def _build_transport_security() -> TransportSecuritySettings:
    allowed_hosts = _parse_csv_env(
        "CODEDNA_MCP_ALLOWED_HOSTS",
        ["127.0.0.1:*", "localhost:*", "[::1]:*"],
    )
    allowed_origins = _parse_csv_env(
        "CODEDNA_MCP_ALLOWED_ORIGINS",
        ["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*"],
    )
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=allowed_hosts,
        allowed_origins=allowed_origins,
    )


def create_remote_mcp_server() -> MCPServer:
    """Build the stateless multi-tenant remote MCPServer."""
    cfg = MCPServerConfig.from_env()
    mcp = MCPServer(
        name="CodeDNA",
        instructions=(
            "Zero-Trust AI Agent Security Gateway (Remote Streamable HTTP). "
            "Every request is authenticated per-agent via Bearer token and routed through execute_tool_request()."
        ),
    )

    @mcp.tool(
        name="list_notes",
        description="List all stored notes through the CodeDNA Zero-Trust gateway (requires notes:read scope).",
    )
    def list_notes(approval_id: str | None = None) -> CallToolResult:
        return _invoke_remote_gateway("list_notes", {}, approval_id=approval_id)

    @mcp.tool(
        name="create_note",
        description="Create a note entry through the CodeDNA Zero-Trust gateway (requires notes:write scope).",
    )
    def create_note(content: str, approval_id: str | None = None) -> CallToolResult:
        return _invoke_remote_gateway("create_note", {"content": content}, approval_id=approval_id)

    @mcp.tool(
        name="query_database",
        description="Execute a read-only SQL SELECT query on permitted tables through CodeDNA (requires db:read scope).",
    )
    def query_database(query: str, approval_id: str | None = None) -> CallToolResult:
        return _invoke_remote_gateway("query_database", {"query": query}, approval_id=approval_id)

    @mcp.tool(
        name="gmail_list_messages",
        description="List Gmail message IDs and thread IDs from the workspace's connected Gmail account (requires gmail:read scope).",
    )
    def gmail_list_messages(
        max_results: int = 10,
        query: str | None = None,
        page_token: str | None = None,
        approval_id: str | None = None,
    ) -> CallToolResult:
        args: dict[str, Any] = {"max_results": max_results}
        if query is not None:
            args["query"] = query
        if page_token is not None:
            args["page_token"] = page_token
        return _invoke_remote_gateway("gmail_list_messages", args, approval_id=approval_id)

    @mcp.tool(
        name="gmail_get_message",
        description="Retrieve Gmail message metadata and snippet from the workspace's connected Gmail account (requires gmail:read scope).",
    )
    def gmail_get_message(message_id: str, approval_id: str | None = None) -> CallToolResult:
        return _invoke_remote_gateway(
            "gmail_get_message",
            {"message_id": message_id},
            approval_id=approval_id,
        )

    if cfg.is_http_fetch_enabled():
        @mcp.tool(
            name="http_fetch",
            description="Perform a bounded GET/HEAD request to an allowlisted domain through CodeDNA (requires http:fetch scope).",
        )
        def http_fetch(
            url: str,
            method: str = "GET",
            approval_id: str | None = None,
        ) -> CallToolResult:
            return _invoke_remote_gateway(
                "http_fetch",
                {"url": url, "method": method},
                approval_id=approval_id,
            )

    return mcp


class RemoteMCPAuthMiddleware:
    """
    Pure ASGI middleware authenticating every remote MCP HTTP request per-agent
    using `Authorization: Bearer <token>` or `x-codedna-token: <token>`.
    """

    def __init__(self, app: Any) -> None:
        self.app = app

    @staticmethod
    async def _send_json_error(send: Any, status_code: int, detail: str) -> None:
        body = json.dumps({"detail": detail}).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": status_code,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})

    @staticmethod
    def _extract_token(headers: dict[bytes, bytes]) -> str | None:
        codedna_tok = headers.get(b"x-codedna-token", b"").decode("latin-1").strip()
        if codedna_tok:
            return codedna_tok
        auth_val = headers.get(b"authorization", b"").decode("latin-1").strip()
        if auth_val.lower().startswith("bearer "):
            bearer = auth_val[7:].strip()
            if bearer:
                return bearer
        return None

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Rate limiting
        if os.getenv("CODEDNA_RATE_LIMIT_ENABLED", "true").strip().lower() not in {"0", "false", "no"}:
            client_ip = scope.get("client")[0] if scope.get("client") else "unknown"
            limit = int(os.getenv("CODEDNA_RATE_LIMIT_REQUESTS", "120"))
            window = int(os.getenv("CODEDNA_RATE_LIMIT_WINDOW_SECONDS", "60"))
            try:
                rate_limiter.check(f"remote_mcp:{client_ip}", max_requests=limit, window_seconds=window)
            except Exception:
                await self._send_json_error(send, 429, "Rate limit exceeded. Please retry later.")
                return

        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        raw_token = self._extract_token(headers)
        if not raw_token:
            await self._send_json_error(send, 401, "Missing agent credentials")
            return

        supplied_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        task = get_task_by_token_hash(supplied_hash)
        if task is None:
            log_event(
                task_id=None,
                tool_name="mcp:remote",
                decision="BLOCK",
                reason="Invalid task credentials",
            )
            await self._send_json_error(send, 401, "Invalid task credentials")
            return

        task_id = str(task["task_id"])
        workspace_id = task.get("workspace_id")

        if task["is_revoked"]:
            log_event(
                task_id=task_id,
                tool_name="mcp:remote",
                decision="BLOCK",
                reason="Task access token has been revoked",
                workspace_id=workspace_id,
            )
            await self._send_json_error(send, 403, "Task access token has been revoked")
            return

        if task.get("expires_at") and task["expires_at"] <= datetime.now(timezone.utc).isoformat():
            log_event(
                task_id=task_id,
                tool_name="mcp:remote",
                decision="BLOCK",
                reason="Task access token has expired",
                workspace_id=workspace_id,
            )
            await self._send_json_error(send, 401, "Task access token has expired")
            return

        ctx_token = _REMOTE_MCP_CONTEXT.set((task_id, raw_token))
        try:
            await self.app(scope, receive, send)
        finally:
            _REMOTE_MCP_CONTEXT.reset(ctx_token)


remote_mcp_server = create_remote_mcp_server()
remote_mcp_asgi = RemoteMCPAuthMiddleware(
    remote_mcp_server.streamable_http_app(
        streamable_http_path="/",
        json_response=True,
        stateless_http=True,
        transport_security=_build_transport_security(),
    )
)
