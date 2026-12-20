import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.database.db import get_audit_logs, get_session
from app.database.models import WorkspaceIntegrationModel
from app.security.crypto import (
    EncryptionConfigError,
    EncryptionError,
    decrypt_secret,
    encrypt_secret,
)
from tests.test_day6_saas_multitenancy import _register_and_headers


def test_crypto_encrypt_decrypt_tamper_and_missing_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CODEDNA_ENCRYPTION_KEY", raising=False)
    with pytest.raises(EncryptionConfigError):
        encrypt_secret("secret-oauth-token")

    monkeypatch.setenv("CODEDNA_ENCRYPTION_KEY", "not-a-valid-fernet-key")
    with pytest.raises(EncryptionConfigError):
        encrypt_secret("secret-oauth-token")

    valid_key = Fernet.generate_key().decode("utf-8")
    monkeypatch.setenv("CODEDNA_ENCRYPTION_KEY", valid_key)

    ciphertext = encrypt_secret("ya29.test-oauth-access-token")
    assert ciphertext != "ya29.test-oauth-access-token"
    assert decrypt_secret(ciphertext) == "ya29.test-oauth-access-token"

    # Tampered ciphertext must fail authentication
    tampered = ciphertext[:-4] + ("AAAA" if not ciphertext.endswith("AAAA") else "BBBB")
    with pytest.raises(EncryptionError):
        decrypt_secret(tampered)


def test_alembic_0004_upgrade_idempotent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "alembic_0004.db"
    monkeypatch.setenv("CODEDNA_DB_PATH", str(db_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)

    backend_root = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_root / "migrations"))

    command.upgrade(alembic_cfg, "head")
    command.upgrade(alembic_cfg, "head")
    assert db_path.exists()


def test_integration_apis_rbac_isolation_and_no_token_leak(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CODEDNA_ENCRYPTION_KEY", Fernet.generate_key().decode("utf-8"))

    user_a, headers_a = _register_and_headers(
        client, email="int-a@acme.io", full_name="Owner A", workspace_name="Int WS A"
    )
    ws_a = user_a["active_workspace_id"]
    now = datetime.now(timezone.utc).isoformat()
    integration_id = str(uuid4())

    with get_session() as session:
        session.add(
            WorkspaceIntegrationModel(
                id=integration_id,
                workspace_id=ws_a,
                provider="gmail",
                external_account_email="ops@acme.io",
                encrypted_access_token=encrypt_secret("access-secret-123"),
                encrypted_refresh_token=encrypt_secret("refresh-secret-456"),
                scopes=json.dumps(["gmail:read"]),
                status="ACTIVE",
                created_by_user_id=user_a["user"]["id"],
                created_at=now,
                updated_at=now,
            )
        )

    # Owner A can list & retrieve safe metadata without tokens
    list_resp = client.get("/integrations", headers=headers_a)
    assert list_resp.status_code == 200
    assert list_resp.json()["count"] == 1
    item = list_resp.json()["integrations"][0]
    assert item["id"] == integration_id
    assert item["provider"] == "gmail"
    assert item["external_account_email"] == "ops@acme.io"
    assert "encrypted_access_token" not in item
    assert "encrypted_refresh_token" not in item
    assert "access-secret-123" not in str(list_resp.json())

    get_resp = client.get(f"/integrations/{integration_id}", headers=headers_a)
    assert get_resp.status_code == 200
    assert "encrypted_access_token" not in get_resp.json()

    # Cross-workspace access denied (404)
    _user_b, headers_b = _register_and_headers(
        client, email="int-b@acme.io", full_name="Owner B", workspace_name="Int WS B"
    )
    assert client.get("/integrations", headers=headers_b).json()["count"] == 0
    assert client.get(f"/integrations/{integration_id}", headers=headers_b).status_code == 404
    assert client.delete(f"/integrations/{integration_id}", headers=headers_b).status_code == 404

    # DEVELOPER cannot list or delete integrations (403)
    client.post("/auth/login", json={"email": "int-a@acme.io", "password": "StrongPass123!"})
    a_csrf = client.get("/auth/me").json()["csrf_token"]
    client.post(
        f"/workspaces/{ws_a}/members",
        headers={"x-csrf-token": a_csrf, "x-workspace-id": ws_a},
        json={"email": "int-b@acme.io", "role": "DEVELOPER"},
    )
    client.post("/auth/login", json={"email": "int-b@acme.io", "password": "StrongPass123!"})
    b_csrf = client.get("/auth/me").json()["csrf_token"]
    dev_headers = {"x-csrf-token": b_csrf, "x-workspace-id": ws_a}
    assert client.get("/integrations", headers=dev_headers).status_code == 403
    assert client.delete(f"/integrations/{integration_id}", headers=dev_headers).status_code == 403

    # Owner A deletes integration -> 200 + audit event recorded without secrets
    client.post("/auth/login", json={"email": "int-a@acme.io", "password": "StrongPass123!"})
    a_csrf = client.get("/auth/me").json()["csrf_token"]
    del_resp = client.delete(
        f"/integrations/{integration_id}",
        headers={"x-csrf-token": a_csrf, "x-workspace-id": ws_a},
    )
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True

    logs = get_audit_logs(workspace_id=ws_a)
    assert any(l["tool_name"] == "integration:gmail:disconnect" for l in logs)
    assert "access-secret-123" not in str(logs)
