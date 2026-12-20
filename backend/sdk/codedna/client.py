from typing import Any

import httpx

from codedna.exceptions import (
    CodeDNAAuthenticationError,
    CodeDNAAuthorizationError,
    CodeDNAConflictError,
    CodeDNAConnectionError,
    CodeDNAError,
    CodeDNANotFoundError,
    CodeDNATimeoutError,
    CodeDNAValidationError,
)
from codedna.models import (
    AuditLogEntry,
    TaskCreated,
    TaskInfo,
    ToolExecutionResult,
    ToolInfo,
)


class CodeDNAClient:
    """
    Developer-facing HTTPX client for the CodeDNA Zero-Trust Security Gateway.

    Agent operations (`execute_tool`) require an agent `token` (and optional `task_id`).
    Administrative operations (`create_task`, `get_task`, `list_tools`, `get_audit_logs`)
    require an `admin_key` and never accept an ordinary agent token as a substitute.
    """

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8000",
        *,
        token: str | None = None,
        task_id: str | None = None,
        admin_key: str | None = None,
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        cleaned_url = base_url.strip().rstrip("/")
        if not cleaned_url:
            raise CodeDNAValidationError("base_url must not be empty")
        self.base_url = cleaned_url

        if token is not None:
            stripped_token = token.strip()
            if not stripped_token:
                raise CodeDNAAuthenticationError(
                    "Agent access token must not be empty or whitespace-only",
                    status_code=401,
                )
            self._token: str | None = stripped_token
        else:
            self._token = None

        self.task_id = task_id.strip() if isinstance(task_id, str) and task_id.strip() else None
        self._admin_key = admin_key.strip() if isinstance(admin_key, str) and admin_key.strip() else None
        self._client = httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(timeout),
            transport=transport,
        )

    def __repr__(self) -> str:
        return (
            f"CodeDNAClient(base_url={self.base_url!r}, "
            f"task_id={self.task_id!r}, "
            f"has_token={bool(self._token)}, "
            f"has_admin_key={bool(self._admin_key)})"
        )

    def __enter__(self) -> "CodeDNAClient":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying HTTPX connection pool."""
        self._client.close()

    def _require_admin_headers(self) -> dict[str, str]:
        if not self._admin_key:
            raise CodeDNAAuthenticationError(
                "Admin credentials (admin_key) are required for this operation",
                status_code=401,
            )
        return {"x-admin-key": self._admin_key}

    def _require_agent_headers(self) -> dict[str, str]:
        if not self._token:
            raise CodeDNAAuthenticationError(
                "Agent access token (token) is required to execute tools",
                status_code=401,
            )
        return {"x-codedna-token": self._token}

    def _request(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> httpx.Response:
        try:
            response = self._client.request(
                method,
                path,
                headers=headers,
                json=json,
                params=params,
            )
        except httpx.TimeoutException as exc:
            raise CodeDNATimeoutError(f"Gateway request timed out: {exc}") from exc
        except httpx.RequestError as exc:
            raise CodeDNAConnectionError(f"Failed to connect to gateway: {exc}") from exc

        if response.status_code < 400:
            return response

        detail = self._extract_error_detail(response)
        status = response.status_code

        if status in (401, 503):
            if (
                status == 401
                and self._token is not None
                and "invalid task credentials" in detail.lower()
                and len(self._token) != 43
            ):
                detail = (
                    f"{detail}. Expected a 43-character CodeDNA agent token "
                    f"(received length {len(self._token)}); check for extra quotes or rotated credentials."
                )
            raise CodeDNAAuthenticationError(detail, status_code=status)
        if status == 403:
            raise CodeDNAAuthorizationError(detail, status_code=status, decision="BLOCK")
        if status == 409:
            raise CodeDNAConflictError(detail, status_code=status)
        if status == 404:
            raise CodeDNANotFoundError(detail, status_code=status)
        if status in (400, 422):
            raise CodeDNAValidationError(detail, status_code=status)
        raise CodeDNAError(detail, status_code=status)

    @staticmethod
    def _extract_error_detail(response: httpx.Response) -> str:
        try:
            payload = response.json()
            if isinstance(payload, dict) and "detail" in payload:
                return str(payload["detail"])
        except ValueError:
            pass
        return response.text or f"HTTP {response.status_code}"

    def create_task(self, name: str, scopes: list[str]) -> TaskCreated:
        """Create a new agent/task identity and receive its one-time access token (admin only)."""
        headers = self._require_admin_headers()
        response = self._request(
            "POST",
            "/tasks",
            headers=headers,
            json={"name": name, "scopes": scopes},
        )
        return TaskCreated.model_validate(response.json())

    def get_task(self, task_id: str | None = None) -> TaskInfo:
        """Retrieve non-secret metadata for a task identity (admin only)."""
        target_task_id = task_id or self.task_id
        if not target_task_id:
            raise CodeDNAValidationError("task_id is required")
        headers = self._require_admin_headers()
        response = self._request("GET", f"/tasks/{target_task_id}", headers=headers)
        return TaskInfo.model_validate(response.json())

    def list_tools(self) -> list[ToolInfo]:
        """List all tools registered on the CodeDNA gateway (admin only)."""
        headers = self._require_admin_headers()
        response = self._request("GET", "/tools", headers=headers)
        tools = response.json().get("tools", [])
        return [ToolInfo.model_validate(item) for item in tools]

    def get_audit_logs(
        self,
        *,
        limit: int = 100,
        task_id: str | None = None,
        decision: str | None = None,
        tool_name: str | None = None,
    ) -> list[AuditLogEntry]:
        """Fetch security audit logs with optional filters (admin only)."""
        headers = self._require_admin_headers()
        params: dict[str, Any] = {"limit": limit}
        if task_id is not None:
            params["task_id"] = task_id
        if decision is not None:
            params["decision"] = decision
        if tool_name is not None:
            params["tool_name"] = tool_name

        response = self._request("GET", "/audit-logs", headers=headers, params=params)
        logs = response.json().get("logs", [])
        return [AuditLogEntry.model_validate(entry) for entry in logs]

    def execute_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
        *,
        task_id: str | None = None,
        approval_id: str | None = None,
    ) -> ToolExecutionResult:
        """Execute a registered tool through the CodeDNA Zero-Trust gateway."""
        headers = self._require_agent_headers()
        payload: dict[str, Any] = {
            "tool_name": tool_name,
            "arguments": arguments if arguments is not None else {},
        }
        effective_task_id = task_id or self.task_id
        if effective_task_id is not None:
            payload["task_id"] = effective_task_id
        if approval_id is not None:
            payload["approval_id"] = approval_id

        response = self._request(
            "POST",
            "/tools/execute",
            headers=headers,
            json=payload,
        )
        return ToolExecutionResult.model_validate(response.json())

    def test_connection(
        self,
        tool_name: str = "list_notes",
        arguments: dict[str, Any] | None = None,
    ) -> dict[str, str]:
        """
        Verify gateway reachability and agent authentication/authorization status.

        Returns a dict with `status` in:
          CONNECTED | INVALID_CREDENTIALS | EXPIRED | REVOKED |
          MISSING_SCOPE | DEFAULT_DENY | GATEWAY_UNAVAILABLE
        """
        try:
            self.execute_tool(tool_name=tool_name, arguments=arguments or {})
            return {"status": "CONNECTED", "detail": "Agent authenticated and authorized"}
        except (CodeDNAConnectionError, CodeDNATimeoutError) as exc:
            return {"status": "GATEWAY_UNAVAILABLE", "detail": exc.message}
        except CodeDNAAuthenticationError as exc:
            lowered = exc.message.lower()
            if "expired" in lowered:
                return {"status": "EXPIRED", "detail": exc.message}
            return {"status": "INVALID_CREDENTIALS", "detail": exc.message}
        except CodeDNAAuthorizationError as exc:
            lowered = exc.message.lower()
            if "revoked" in lowered:
                return {"status": "REVOKED", "detail": exc.message}
            if "permission" in lowered or "scope" in lowered:
                return {"status": "MISSING_SCOPE", "detail": exc.message}
            if "default deny" in lowered:
                return {"status": "DEFAULT_DENY", "detail": exc.message}
            return {"status": "BLOCKED", "detail": exc.message}
