import json
import sys
from pathlib import Path
from typing import Any

import httpx
from mcp.server import MCPServer
from mcp.types import CallToolResult, TextContent

from app.approvals.service import ApprovalConflictError, ApprovalSecurityError
from app.gateway.proxy import InvalidCredentialsError, execute_tool_request
from app.mcp_server.config import MCPServerConfig

# Ensure local SDK package is importable even if not installed as editable wheel
_SDK_ROOT = Path(__file__).resolve().parents[2] / "sdk"
if str(_SDK_ROOT) not in sys.path:
    sys.path.insert(0, str(_SDK_ROOT))

from codedna.client import CodeDNAClient  # noqa: E402
from codedna.exceptions import (  # noqa: E402
    CodeDNAAuthenticationError,
    CodeDNAAuthorizationError,
    CodeDNAConflictError,
    CodeDNAConnectionError,
    CodeDNAError,
    CodeDNANotFoundError,
    CodeDNATimeoutError,
    CodeDNAValidationError,
)


def _text_result(payload: dict[str, Any], *, is_error: bool = False) -> CallToolResult:
    return CallToolResult(
        is_error=is_error,
        structured_content=payload,
        content=[TextContent(type="text", text=json.dumps(payload, indent=2, ensure_ascii=False))],
    )


def _format_gateway_outcome(tool_name: str, outcome: dict[str, Any]) -> CallToolResult:
    decision = outcome.get("decision")
    if decision == "PENDING_APPROVAL":
        approval_id = outcome.get("approval_id")
        payload = {
            "status": "PENDING_APPROVAL",
            "decision": "PENDING_APPROVAL",
            "tool": tool_name,
            "task_id": outcome.get("task_id"),
            "approval_id": approval_id,
            "expires_at": outcome.get("expires_at"),
            "policy_id": outcome.get("policy_id"),
            "reason": outcome.get("reason"),
            "instructions": (
                f"Tool '{tool_name}' was NOT executed and requires administrator approval. "
                f"Ask an administrator to approve request '{approval_id}' via "
                f"POST /approvals/{approval_id}/approve (or the CodeDNA dashboard), "
                f"then retry this exact tool call with approval_id='{approval_id}'."
            ),
        }
        return _text_result(payload, is_error=False)

    payload = {
        "status": "ALLOW",
        "decision": "ALLOW",
        "tool": tool_name,
        "task_id": outcome.get("task_id"),
        "policy_id": outcome.get("policy_id"),
        "approval_id": outcome.get("approval_id"),
        "result": outcome.get("result"),
    }
    return _text_result(payload, is_error=False)


def _error_result(
    *,
    tool_name: str,
    status: str,
    error_type: str,
    message: str,
) -> CallToolResult:
    payload = {
        "status": status,
        "error_type": error_type,
        "tool": tool_name,
        "message": message,
    }
    return _text_result(payload, is_error=True)


def create_codedna_mcp_server(
    config: MCPServerConfig | None = None,
    *,
    http_transport: httpx.BaseTransport | None = None,
) -> MCPServer:
    """
    Build a CodeDNA MCP server bound to operator-configured agent credentials.

    All tool invocations route strictly through the CodeDNA gateway (`execute_tool_request`
    in direct mode, or `POST /tools/execute` via `CodeDNAClient` in HTTP mode).
    LLM-controlled tool arguments never include or override `task_id` or `token`.
    """
    cfg = config or MCPServerConfig.from_env()

    mcp = MCPServer(
        name="CodeDNA",
        instructions=(
            "Zero-Trust AI Agent Security Gateway. All tool calls are authenticated using "
            "server-bound credentials and evaluated against scope, policy, and human approval rules."
        ),
    )

    def invoke_gateway(
        tool_name: str,
        arguments: dict[str, Any],
        approval_id: str | None = None,
    ) -> CallToolResult:
        if not cfg.token:
            return _error_result(
                tool_name=tool_name,
                status="UNAUTHORIZED",
                error_type="MissingCredentials",
                message="MCP server has no operator-configured CodeDNA access token.",
            )

        if cfg.mode == "http":
            if not cfg.gateway_url:
                return _error_result(
                    tool_name=tool_name,
                    status="CONFIGURATION_ERROR",
                    error_type="MissingGatewayURL",
                    message="CODEDNA_GATEWAY_URL must be set when MCP mode is 'http'.",
                )
            try:
                with CodeDNAClient(
                    base_url=cfg.gateway_url,
                    token=cfg.token,
                    task_id=cfg.task_id,
                    timeout=cfg.timeout,
                    transport=http_transport,
                ) as client:
                    exec_result = client.execute_tool(
                        tool_name=tool_name,
                        arguments=arguments,
                        approval_id=approval_id,
                    )
                return _format_gateway_outcome(tool_name, exec_result.model_dump())
            except CodeDNAAuthenticationError as exc:
                return _error_result(
                    tool_name=tool_name,
                    status="UNAUTHORIZED",
                    error_type="AuthenticationError",
                    message=exc.message,
                )
            except CodeDNAAuthorizationError as exc:
                return _error_result(
                    tool_name=tool_name,
                    status="BLOCKED",
                    error_type="AuthorizationError",
                    message=exc.message,
                )
            except CodeDNAConflictError as exc:
                return _error_result(
                    tool_name=tool_name,
                    status="CONFLICT",
                    error_type="ApprovalConflictError",
                    message=exc.message,
                )
            except (CodeDNAValidationError, CodeDNANotFoundError) as exc:
                return _error_result(
                    tool_name=tool_name,
                    status="BLOCKED",
                    error_type=type(exc).__name__,
                    message=exc.message,
                )
            except (CodeDNATimeoutError, CodeDNAConnectionError, CodeDNAError) as exc:
                return _error_result(
                    tool_name=tool_name,
                    status="GATEWAY_ERROR",
                    error_type=type(exc).__name__,
                    message=exc.message,
                )

        # Direct in-process gateway mode: always calls execute_tool_request(), never registry handlers
        try:
            outcome = execute_tool_request(
                task_id=cfg.task_id,
                token=cfg.token,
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

    @mcp.tool(
        name="list_notes",
        description="List all stored notes through the CodeDNA Zero-Trust gateway (requires notes:read scope).",
    )
    def list_notes(approval_id: str | None = None) -> CallToolResult:
        return invoke_gateway("list_notes", {}, approval_id=approval_id)

    @mcp.tool(
        name="create_note",
        description="Create a note entry through the CodeDNA Zero-Trust gateway (requires notes:write scope).",
    )
    def create_note(content: str, approval_id: str | None = None) -> CallToolResult:
        return invoke_gateway("create_note", {"content": content}, approval_id=approval_id)

    @mcp.tool(
        name="query_database",
        description="Execute a read-only SQL SELECT query on permitted tables through CodeDNA (requires db:read scope).",
    )
    def query_database(query: str, approval_id: str | None = None) -> CallToolResult:
        return invoke_gateway("query_database", {"query": query}, approval_id=approval_id)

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
        return invoke_gateway("gmail_list_messages", args, approval_id=approval_id)

    @mcp.tool(
        name="gmail_get_message",
        description="Retrieve Gmail message metadata and snippet from the workspace's connected Gmail account (requires gmail:read scope).",
    )
    def gmail_get_message(message_id: str, approval_id: str | None = None) -> CallToolResult:
        return invoke_gateway(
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
            return invoke_gateway(
                "http_fetch",
                {"url": url, "method": method},
                approval_id=approval_id,
            )

    return mcp
