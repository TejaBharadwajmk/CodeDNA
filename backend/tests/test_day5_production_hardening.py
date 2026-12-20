from datetime import datetime, timedelta, timezone
from pathlib import Path
import socket
from typing import Any

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.database.db import get_session, verify_audit_chain
from app.database.models import AuditLogModel, TaskModel
from app.gateway.tools_http import http_fetch
from app.security.rate_limit import rate_limiter
from tests.conftest import create_agent_task, create_policy_rule


def test_alembic_upgrade_head_is_idempotent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "alembic_test.db"
    monkeypatch.setenv("CODEDNA_DB_PATH", str(db_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)

    backend_root = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_root / "migrations"))

    command.upgrade(alembic_cfg, "head")
    # Running upgrade head a second time must be a safe no-op
    command.upgrade(alembic_cfg, "head")
    assert db_path.exists()


def test_admin_key_rotation(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CODEDNA_ADMIN_KEYS", "old-key-v1,new-key-v2")
    monkeypatch.delenv("CODEDNA_ADMIN_KEY", raising=False)

    assert client.get("/tools", headers={"x-admin-key": "old-key-v1"}).status_code == 200
    assert client.get("/tools", headers={"x-admin-key": "new-key-v2"}).status_code == 200
    assert client.get("/tools", headers={"x-admin-key": "invalid-key"}).status_code == 401


def test_agent_token_rotation_and_expiration(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    created = client.post(
        "/tasks",
        headers=admin_headers,
        json={"name": "rotatable-agent", "scopes": ["notes:read"], "expires_in_hours": 24},
    ).json()
    create_policy_rule(client, admin_headers, tool_name="list_notes", decision="ALLOW")

    old_token = created["access_token"]
    assert (
        client.post(
            "/tools/execute",
            headers={"x-codedna-token": old_token},
            json={"task_id": created["task_id"], "tool_name": "list_notes", "arguments": {}},
        ).status_code
        == 200
    )

    # Rotate token -> old token stops working immediately, new token works
    rot = client.post(f"/tasks/{created['task_id']}/rotate", headers=admin_headers)
    assert rot.status_code == 200
    new_token = rot.json()["access_token"]
    assert new_token != old_token

    assert (
        client.post(
            "/tools/execute",
            headers={"x-codedna-token": old_token},
            json={"task_id": created["task_id"], "tool_name": "list_notes", "arguments": {}},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/tools/execute",
            headers={"x-codedna-token": new_token},
            json={"task_id": created["task_id"], "tool_name": "list_notes", "arguments": {}},
        ).status_code
        == 200
    )

    # Expired agent token is rejected
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    with get_session() as session:
        row = session.get(TaskModel, created["task_id"])
        assert row is not None
        row.expires_at = past

    assert (
        client.post(
            "/tools/execute",
            headers={"x-codedna-token": new_token},
            json={"task_id": created["task_id"], "tool_name": "list_notes", "arguments": {}},
        ).status_code
        == 401
    )


def test_http_fetch_pins_connection_to_validated_ip(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CODEDNA_HTTP_ALLOWLIST", "example.com")
    captured: dict[str, Any] = {}

    def public_resolver(host: str, port: int, type: int = 0) -> list[Any]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["host_header"] = request.headers.get("host")
        captured["sni_hostname"] = request.extensions.get("sni_hostname")
        return httpx.Response(200, content=b"pinned ok")

    transport = httpx.MockTransport(handler)
    result = http_fetch(
        {"url": "https://example.com/resource"},
        client_factory=lambda: httpx.Client(transport=transport, follow_redirects=False),
        resolver=public_resolver,
    )
    assert result["pinned_ip"] == "93.184.216.34"
    assert captured["url"].startswith("https://93.184.216.34/")
    assert captured["host_header"] == "example.com"
    assert captured["sni_hostname"] == "example.com"


def test_audit_hash_chain_verification_and_tamper_detection(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    task = create_agent_task(client, admin_headers, scopes=["notes:read"])
    create_policy_rule(client, admin_headers, tool_name="list_notes", decision="ALLOW")

    for _ in range(3):
        assert (
            client.post(
                "/tools/execute",
                headers={"x-codedna-token": task["access_token"]},
                json={"task_id": task["task_id"], "tool_name": "list_notes", "arguments": {}},
            ).status_code
            == 200
        )

    verify_ok = client.get("/audit-logs/verify", headers=admin_headers)
    assert verify_ok.status_code == 200
    assert verify_ok.json()["valid"] is True
    assert verify_ok.json()["chained_records"] == 3

    # Tamper with an audit record in DB -> verification must fail
    with get_session() as session:
        row = session.get(AuditLogModel, 2)
        assert row is not None
        row.reason = "TAMPERED_REASON"

    tamper_check = verify_audit_chain()
    assert tamper_check["valid"] is False
    assert tamper_check["broken_event_id"] == 2


def test_rate_limiting_body_size_limit_and_ready_probe(
    client: TestClient, admin_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert client.get("/ready").status_code == 200

    # Body size limit (100 bytes)
    monkeypatch.setenv("CODEDNA_MAX_BODY_BYTES", "100")
    oversized = client.post(
        "/tasks",
        headers=admin_headers,
        json={"name": "a" * 95, "scopes": ["notes:read"]},
    )
    assert oversized.status_code == 413
    monkeypatch.delenv("CODEDNA_MAX_BODY_BYTES", raising=False)

    # Rate limit (3 requests per 60s)
    rate_limiter.reset()
    monkeypatch.setenv("CODEDNA_RATE_LIMIT_REQUESTS", "3")
    monkeypatch.setenv("CODEDNA_RATE_LIMIT_WINDOW_SECONDS", "60")
    try:
        for _ in range(3):
            assert client.get("/tools", headers=admin_headers).status_code == 200
        assert client.get("/tools", headers=admin_headers).status_code == 429
    finally:
        rate_limiter.reset()


def test_auth_rate_limits_not_loosened_by_global_override(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    rate_limiter.reset()
    monkeypatch.setenv("CODEDNA_RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("CODEDNA_RATE_LIMIT_REQUESTS", "120")
    monkeypatch.setenv("CODEDNA_RATE_LIMIT_WINDOW_SECONDS", "60")
    try:
        # auth_forgot has default_limit=15; global 120 must NOT loosen it
        for i in range(15):
            resp = client.post("/auth/forgot-password", json={"email": f"u{i}@example.com"})
            assert resp.status_code == 200
        blocked = client.post("/auth/forgot-password", json={"email": "u99@example.com"})
        assert blocked.status_code == 429
    finally:
        rate_limiter.reset()


def test_jwt_secret_fails_fast_in_postgres_production_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.auth.service import get_jwt_secret

    monkeypatch.delenv("CODEDNA_JWT_SECRET", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://codedna:pass@postgres:5432/codedna")
    with pytest.raises(RuntimeError, match="CODEDNA_JWT_SECRET"):
        get_jwt_secret()

    # Local SQLite dev mode retains fallback
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert len(get_jwt_secret()) >= 32
