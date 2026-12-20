import httpx
import pytest
from fastapi.testclient import TestClient

from codedna import (
    CodeDNAAuthenticationError,
    CodeDNAAuthorizationError,
    CodeDNAClient,
    CodeDNAConnectionError,
    CodeDNATimeoutError,
    CodeDNAValidationError,
)
from tests.conftest import ADMIN_KEY, create_policy_rule
from tests.test_mcp_integration import FastAPITestClientTransport


def test_sdk_end_to_end_and_token_only_auth(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    transport = FastAPITestClientTransport(client)
    create_policy_rule(client, admin_headers, tool_name="create_note", decision="ALLOW")
    create_policy_rule(client, admin_headers, tool_name="list_notes", decision="ALLOW")

    with CodeDNAClient(
        base_url="http://testserver",
        admin_key=ADMIN_KEY,
        transport=transport,
    ) as admin_sdk:
        created = admin_sdk.create_task("sdk-agent", ["notes:read", "notes:write"])
        assert created.task_id
        assert created.access_token

        task_info = admin_sdk.get_task(created.task_id)
        assert task_info.name == "sdk-agent"
        assert task_info.is_revoked is False

        tools = admin_sdk.list_tools()
        assert {t.name for t in tools} >= {"list_notes", "create_note", "query_database", "http_fetch"}

    # Developer experience: token-only initialization (no task_id required)
    with CodeDNAClient(
        base_url="http://testserver",
        token=created.access_token,
        transport=transport,
    ) as agent_sdk:
        # Secrets must not appear in repr()
        assert created.access_token not in repr(agent_sdk)

        write_res = agent_sdk.execute_tool("create_note", {"content": "hello from sdk"})
        assert write_res.decision == "ALLOW"
        assert write_res.result["note"]["content"] == "hello from sdk"

        read_res = agent_sdk.execute_tool("list_notes", {})
        assert read_res.decision == "ALLOW"
        assert read_res.result["count"] == 1

        # Ordinary agent credentials cannot invoke admin operations
        with pytest.raises(CodeDNAAuthenticationError):
            agent_sdk.create_task("unauthorized", ["notes:read"])
        with pytest.raises(CodeDNAAuthenticationError):
            agent_sdk.get_audit_logs()
        with pytest.raises(CodeDNAAuthenticationError):
            agent_sdk.list_tools()

    # Admin verifies audit logs recorded SDK invocations
    with CodeDNAClient(
        base_url="http://testserver",
        admin_key=ADMIN_KEY,
        transport=transport,
    ) as admin_sdk:
        logs = admin_sdk.get_audit_logs(task_id=created.task_id)
        assert len(logs) == 2
        assert {log.tool_name for log in logs} == {"create_note", "list_notes"}
        assert all(log.decision == "ALLOW" for log in logs)


def test_sdk_invalid_and_revoked_token_handling(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    transport = FastAPITestClientTransport(client)
    create_policy_rule(client, admin_headers, tool_name="list_notes", decision="ALLOW")

    with CodeDNAClient(
        base_url="http://testserver",
        admin_key=ADMIN_KEY,
        transport=transport,
    ) as admin_sdk:
        created = admin_sdk.create_task("revokable-agent", ["notes:read"])

    # Invalid token
    with CodeDNAClient(
        base_url="http://testserver",
        token="invalid-token-value",
        task_id=created.task_id,
        transport=transport,
    ) as bad_sdk:
        with pytest.raises(CodeDNAAuthenticationError):
            bad_sdk.execute_tool("list_notes", {})

    # Valid token before and after revocation
    with CodeDNAClient(
        base_url="http://testserver",
        token=created.access_token,
        task_id=created.task_id,
        transport=transport,
    ) as agent_sdk:
        assert agent_sdk.execute_tool("list_notes", {}).decision == "ALLOW"

        assert client.post(f"/tasks/{created.task_id}/revoke", headers=admin_headers).status_code == 200

        with pytest.raises(CodeDNAAuthorizationError) as exc_info:
            agent_sdk.execute_tool("list_notes", {})
        assert "revoked" in str(exc_info.value).lower()


def test_sdk_timeout_connection_and_validation_errors(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    # Timeout error
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    with CodeDNAClient(
        base_url="http://testserver",
        token="some-token",
        transport=httpx.MockTransport(timeout_handler),
    ) as timeout_sdk:
        with pytest.raises(CodeDNATimeoutError):
            timeout_sdk.execute_tool("list_notes", {})

    # Connection error
    def conn_error_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    with CodeDNAClient(
        base_url="http://testserver",
        token="some-token",
        transport=httpx.MockTransport(conn_error_handler),
    ) as conn_sdk:
        with pytest.raises(CodeDNAConnectionError):
            conn_sdk.execute_tool("list_notes", {})

    # Validation error from gateway (e.g. missing content on create_note)
    transport = FastAPITestClientTransport(client)
    with CodeDNAClient(
        base_url="http://testserver",
        admin_key=ADMIN_KEY,
        transport=transport,
    ) as admin_sdk:
        created = admin_sdk.create_task("val-agent", ["notes:write"])

    with CodeDNAClient(
        base_url="http://testserver",
        token=created.access_token,
        transport=transport,
    ) as agent_sdk:
        with pytest.raises(CodeDNAValidationError):
            agent_sdk.execute_tool("create_note", {})
