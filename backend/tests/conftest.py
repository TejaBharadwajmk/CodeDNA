from pathlib import Path
from typing import Any, Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.security.rate_limit import rate_limiter

ADMIN_KEY = "test-admin-key-12345"


@pytest.fixture()
def test_db_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    rate_limiter.reset()
    db_path = tmp_path / "test_codedna.db"
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("CODEDNA_DB_PATH", str(db_path))
    monkeypatch.setenv("CODEDNA_ADMIN_KEY", ADMIN_KEY)
    monkeypatch.setenv("CODEDNA_HTTP_ALLOWLIST", "example.com,httpbin.org")
    return db_path


@pytest.fixture()
def client(test_db_path: Path) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def admin_headers() -> dict[str, str]:
    return {"x-admin-key": ADMIN_KEY}


def create_agent_task(
    client: TestClient,
    admin_headers: dict[str, str],
    name: str = "test-agent",
    scopes: list[str] | None = None,
) -> dict[str, Any]:
    resp = client.post(
        "/tasks",
        headers=admin_headers,
        json={"name": name, "scopes": scopes if scopes is not None else ["notes:read", "notes:write"]},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def create_policy_rule(
    client: TestClient,
    admin_headers: dict[str, str],
    *,
    name: str = "Allow rule",
    task_id: str = "*",
    tool_name: str = "list_notes",
    decision: str = "ALLOW",
    enabled: bool = True,
    priority: int = 100,
    reason: str = "Test policy",
    conditions: dict[str, Any] | None = None,
) -> dict[str, Any]:
    resp = client.post(
        "/policies",
        headers=admin_headers,
        json={
            "name": name,
            "task_id": task_id,
            "tool_name": tool_name,
            "decision": decision,
            "enabled": enabled,
            "priority": priority,
            "reason": reason,
            "conditions": conditions or {},
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()
