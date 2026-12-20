import socket
from typing import Any

import httpx
from fastapi.testclient import TestClient

from app.gateway.tools_http import MAX_RESPONSE_BYTES, http_fetch
from tests.conftest import create_agent_task, create_policy_rule


def test_query_database_read_only_and_restrictions(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    task = create_agent_task(client, admin_headers, scopes=["notes:write", "db:read"])
    create_policy_rule(client, admin_headers, tool_name="create_note", decision="ALLOW")
    create_policy_rule(client, admin_headers, tool_name="query_database", decision="ALLOW")

    # Seed one note
    client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={"task_id": task["task_id"], "tool_name": "create_note", "arguments": {"content": "hello sql"}},
    )

    # Valid SELECT on notes
    ok = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={"task_id": task["task_id"], "tool_name": "query_database", "arguments": {"query": "SELECT id, content FROM notes"}},
    )
    assert ok.status_code == 200
    assert ok.json()["result"]["count"] == 1
    assert ok.json()["result"]["rows"][0]["content"] == "hello sql"

    # Blocked SQL variants
    bad_queries = [
        "DROP TABLE notes",
        "DELETE FROM notes",
        "INSERT INTO notes (id, content, created_at) VALUES ('1', 'x', 'now')",
        "UPDATE notes SET content = 'hacked'",
        "SELECT * FROM notes; DROP TABLE notes;",
        "SELECT task_id, token_hash FROM tasks",
        "SELECT name FROM sqlite_master",
        "PRAGMA table_info(tasks)",
    ]
    for query in bad_queries:
        resp = client.post(
            "/tools/execute",
            headers={"x-codedna-token": task["access_token"]},
            json={"task_id": task["task_id"], "tool_name": "query_database", "arguments": {"query": query}},
        )
        assert resp.status_code == 400, f"Expected 400 for query: {query}, got {resp.status_code}"


def test_http_fetch_ssrf_restrictions(
    client: TestClient, admin_headers: dict[str, str], monkeypatch
) -> None:
    task = create_agent_task(client, admin_headers, scopes=["http:fetch"])
    create_policy_rule(client, admin_headers, tool_name="http_fetch", decision="ALLOW")

    # Mock DNS resolver: example.com -> public IP, internal.example.com -> private IP
    def fake_getaddrinfo(host: str, port: int, type: int = 0) -> list[Any]:
        if host == "private-dns.example.com":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.50", port))]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    monkeypatch.setattr("app.gateway.tools_http.socket.getaddrinfo", fake_getaddrinfo)

    blocked_urls = [
        "http://localhost:8000/health",
        "http://127.0.0.1:8000/audit-logs",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/admin",
        "http://[::1]/",
        "http://evil.com/steal",
        "https://private-dns.example.com/secret",
    ]
    for url in blocked_urls:
        resp = client.post(
            "/tools/execute",
            headers={"x-codedna-token": task["access_token"]},
            json={"task_id": task["task_id"], "tool_name": "http_fetch", "arguments": {"url": url}},
        )
        assert resp.status_code == 403, f"Expected 403 for {url}, got {resp.status_code}: {resp.text}"

    # Disallowed method and userinfo trick
    bad_method = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={"task_id": task["task_id"], "tool_name": "http_fetch", "arguments": {"url": "https://example.com", "method": "POST"}},
    )
    assert bad_method.status_code == 400

    userinfo_url = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={"task_id": task["task_id"], "tool_name": "http_fetch", "arguments": {"url": "https://example.com@evil.com/"}},
    )
    assert userinfo_url.status_code == 400


def test_http_fetch_redirect_revalidation_and_size_limit(monkeypatch) -> None:
    def public_resolver(host: str, port: int, type: int = 0) -> list[Any]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    # Disabled by default when CODEDNA_HTTP_ALLOWLIST is unset
    monkeypatch.delenv("CODEDNA_HTTP_ALLOWLIST", raising=False)
    try:
        http_fetch({"url": "https://example.com/blocked"}, resolver=public_resolver)
        assert False, "Expected PermissionError when allowlist is unset"
    except PermissionError as exc:
        assert "allowlist" in str(exc).lower()

    monkeypatch.setenv("CODEDNA_HTTP_ALLOWLIST", "example.com")

    # Redirect to localhost must be blocked
    def redirect_to_localhost(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://127.0.0.1:8000/internal"})

    transport_redirect = httpx.MockTransport(redirect_to_localhost)
    try:
        http_fetch(
            {"url": "https://example.com/start"},
            client_factory=lambda: httpx.Client(transport=transport_redirect, follow_redirects=False),
            resolver=public_resolver,
        )
        assert False, "Expected PermissionError for redirect to localhost"
    except PermissionError as exc:
        assert "blocked" in str(exc).lower()

    # Oversized response must be rejected
    def oversized_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"A" * (MAX_RESPONSE_BYTES + 100))

    transport_large = httpx.MockTransport(oversized_handler)
    try:
        http_fetch(
            {"url": "https://example.com/huge"},
            client_factory=lambda: httpx.Client(transport=transport_large, follow_redirects=False),
            resolver=public_resolver,
        )
        assert False, "Expected ValueError for oversized response"
    except ValueError as exc:
        assert "size" in str(exc).lower()

    # Valid allowlisted fetch succeeds
    def ok_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/plain"}, content=b"safe body")

    transport_ok = httpx.MockTransport(ok_handler)
    result = http_fetch(
        {"url": "https://example.com/ok"},
        client_factory=lambda: httpx.Client(transport=transport_ok, follow_redirects=False),
        resolver=public_resolver,
    )
    assert result["status_code"] == 200
    assert result["body"] == "safe body"


def test_audit_logging_persists_events_and_redacts_secrets(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    task = create_agent_task(client, admin_headers, scopes=["notes:write"])
    create_policy_rule(client, admin_headers, tool_name="create_note", decision="REQUIRE_APPROVAL")

    # Trigger PENDING_APPROVAL with secret-like text in argument
    pending = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={
            "task_id": task["task_id"],
            "tool_name": "create_note",
            "arguments": {"content": "Authorization: Bearer super_secret_jwt_token_123"},
        },
    )
    assert pending.status_code == 202

    # Trigger BLOCK via wrong token + sensitive field in arguments
    client.post(
        "/tools/execute",
        headers={"x-codedna-token": "bad-token"},
        json={
            "task_id": task["task_id"],
            "tool_name": "create_note",
            "arguments": {"content": "hello", "api_key": "sk-live-secret-999"},
        },
    )

    logs_resp = client.get(f"/audit-logs?task_id={task['task_id']}", headers=admin_headers)
    assert logs_resp.status_code == 200
    logs = logs_resp.json()["logs"]
    assert len(logs) == 2

    decisions = {entry["decision"] for entry in logs}
    assert decisions == {"PENDING_APPROVAL", "BLOCK"}

    serialized = str(logs)
    assert "super_secret_jwt_token_123" not in serialized
    assert "sk-live-secret-999" not in serialized
    assert "[REDACTED]" in serialized
