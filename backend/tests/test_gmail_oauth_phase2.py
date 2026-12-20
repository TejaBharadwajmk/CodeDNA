from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.database.db import get_audit_logs, get_session
from app.database.models import OAuthStateModel, WorkspaceIntegrationModel
from app.integrations.gmail_oauth import GMAIL_READONLY_SCOPE
from app.security.crypto import decrypt_secret
from tests.test_day6_saas_multitenancy import _register_and_headers


def _set_google_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CODEDNA_ENCRYPTION_KEY", Fernet.generate_key().decode("utf-8"))
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-google-client-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-google-client-secret")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", "http://127.0.0.1:8000/integrations/gmail/callback")


def _mock_google_transport(
    *,
    email: str = "alice@gmail.com",
    access_token: str = "ya29.mock-access-token",
    refresh_token: str | None = "1//mock-refresh-token",
    token_status: int = 200,
) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://oauth2.googleapis.com/token":
            if token_status != 200:
                return httpx.Response(token_status, json={"error": "invalid_grant"})
            payload: dict = {
                "access_token": access_token,
                "expires_in": 3600,
                "scope": f"{GMAIL_READONLY_SCOPE} openid email",
                "token_type": "Bearer",
            }
            if refresh_token is not None:
                payload["refresh_token"] = refresh_token
            return httpx.Response(200, json=payload)

        if str(request.url) == "https://www.googleapis.com/oauth2/v2/userinfo":
            return httpx.Response(200, json={"email": email})

        return httpx.Response(404)

    return httpx.MockTransport(handler)


def test_gmail_oauth_config_failure_returns_503(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("GOOGLE_REDIRECT_URI", raising=False)

    _user, headers = _register_and_headers(
        client, email="cfg@acme.io", full_name="Cfg Owner", workspace_name="Cfg WS"
    )
    resp = client.get("/integrations/gmail/connect", headers=headers, follow_redirects=False)
    assert resp.status_code == 503


def test_gmail_oauth_full_flow_encryption_duplicate_and_audit(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_google_env(monkeypatch)
    user_a, headers_a = _register_and_headers(
        client, email="oauth-a@acme.io", full_name="OAuth A", workspace_name="OAuth WS A"
    )
    ws_a = user_a["active_workspace_id"]

    # 1. Initiate OAuth -> 302 redirect to Google with PKCE S256
    connect_resp = client.get("/integrations/gmail/connect", headers=headers_a, follow_redirects=False)
    assert connect_resp.status_code == 302
    location = connect_resp.headers["location"]
    parsed = urlparse(location)
    assert parsed.netloc == "accounts.google.com"
    qs = parse_qs(parsed.query)
    assert qs["code_challenge_method"] == ["S256"]
    assert qs["access_type"] == ["offline"]
    assert GMAIL_READONLY_SCOPE in qs["scope"][0]
    raw_state = qs["state"][0]

    # 2. Callback exchanges code, encrypts tokens, and stores integration
    transport = _mock_google_transport(
        email="alice.gmail@gmail.com",
        access_token="ya29.secret-access-1",
        refresh_token="1//secret-refresh-1",
    )
    real_client = httpx.Client
    monkeypatch.setattr(
        "app.integrations.gmail_oauth.httpx.Client",
        lambda **kwargs: real_client(transport=transport, **kwargs),
    )

    cb_resp = client.get(f"/integrations/gmail/callback?state={raw_state}&code=auth-code-1")
    assert cb_resp.status_code == 200
    body = cb_resp.json()
    assert body["status"] == "connected"
    assert body["integration"]["external_account_email"] == "alice.gmail@gmail.com"
    assert "ya29.secret-access-1" not in str(body)
    assert "1//secret-refresh-1" not in str(body)

    # 3. Reusing the same state must fail
    replay_resp = client.get(f"/integrations/gmail/callback?state={raw_state}&code=auth-code-1")
    assert replay_resp.status_code == 400

    # 4. Duplicate connection without refresh_token preserves existing encrypted_refresh_token
    connect_2 = client.get("/integrations/gmail/connect", headers=headers_a, follow_redirects=False)
    state_2 = parse_qs(urlparse(connect_2.headers["location"]).query)["state"][0]
    transport_no_refresh = _mock_google_transport(
        email="alice.gmail@gmail.com",
        access_token="ya29.secret-access-2",
        refresh_token=None,
    )
    monkeypatch.setattr(
        "app.integrations.gmail_oauth.httpx.Client",
        lambda **kwargs: real_client(transport=transport_no_refresh, **kwargs),
    )
    cb_2 = client.get(f"/integrations/gmail/callback?state={state_2}&code=auth-code-2")
    assert cb_2.status_code == 200

    with get_session() as session:
        rows = session.query(WorkspaceIntegrationModel).filter_by(workspace_id=ws_a).all()
        assert len(rows) == 1
        assert decrypt_secret(rows[0].encrypted_access_token) == "ya29.secret-access-2"
        assert rows[0].encrypted_refresh_token is not None
        assert decrypt_secret(rows[0].encrypted_refresh_token) == "1//secret-refresh-1"

    # 5. Cross-workspace isolation: Workspace B cannot see Workspace A's Gmail integration
    _user_b, headers_b = _register_and_headers(
        client, email="oauth-b@acme.io", full_name="OAuth B", workspace_name="OAuth WS B"
    )
    assert client.get("/integrations", headers=headers_b).json()["count"] == 0

    # 6. Audit events recorded without secrets
    logs = get_audit_logs(workspace_id=ws_a)
    decisions = {l["decision"] for l in logs}
    assert "GMAIL_OAUTH_STARTED" in decisions
    assert "GMAIL_CONNECTED" in decisions
    assert "GMAIL_OAUTH_FAILED" in decisions
    assert "ya29.secret-access-1" not in str(logs)
    assert "1//secret-refresh-1" not in str(logs)


def test_gmail_oauth_invalid_expired_state_and_rbac(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_google_env(monkeypatch)
    user_a, headers_a = _register_and_headers(
        client, email="rbac-a@acme.io", full_name="RBAC A", workspace_name="RBAC WS"
    )
    ws_a = user_a["active_workspace_id"]

    # Invalid state -> 400
    assert client.get("/integrations/gmail/callback?state=nonexistent&code=abc").status_code == 400

    # Expired state -> 400
    connect_resp = client.get("/integrations/gmail/connect", headers=headers_a, follow_redirects=False)
    raw_state = parse_qs(urlparse(connect_resp.headers["location"]).query)["state"][0]
    past = (datetime.now(timezone.utc) - timedelta(minutes=15)).isoformat()
    with get_session() as session:
        st = session.query(OAuthStateModel).first()
        assert st is not None
        st.expires_at = past
    assert client.get(f"/integrations/gmail/callback?state={raw_state}&code=abc").status_code == 400

    # DEVELOPER cannot initiate Gmail OAuth -> 403
    _user_dev, _ = _register_and_headers(
        client, email="dev-oauth@acme.io", full_name="Dev", workspace_name="Dev WS"
    )
    client.post("/auth/login", json={"email": "rbac-a@acme.io", "password": "StrongPass123!"})
    a_csrf = client.get("/auth/me").json()["csrf_token"]
    client.post(
        f"/workspaces/{ws_a}/members",
        headers={"x-csrf-token": a_csrf, "x-workspace-id": ws_a},
        json={"email": "dev-oauth@acme.io", "role": "DEVELOPER"},
    )
    client.post("/auth/login", json={"email": "dev-oauth@acme.io", "password": "StrongPass123!"})
    dev_csrf = client.get("/auth/me").json()["csrf_token"]
    assert (
        client.get(
            "/integrations/gmail/connect",
            headers={"x-csrf-token": dev_csrf, "x-workspace-id": ws_a},
            follow_redirects=False,
        ).status_code
        == 403
    )
