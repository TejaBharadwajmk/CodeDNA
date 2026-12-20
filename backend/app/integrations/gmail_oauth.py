import base64
import hashlib
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Callable
from urllib.parse import urlencode
from uuid import uuid4

import httpx
from sqlalchemy import select, update

from app.audit.logger import log_event
from app.database.models import OAuthStateModel, WorkspaceIntegrationModel
from app.database.session import get_session
from app.integrations.models import IntegrationPublic
from app.integrations.service import _to_public
from app.security.crypto import decrypt_secret, encrypt_secret

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"

GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
GOOGLE_OAUTH_SCOPES = f"{GMAIL_READONLY_SCOPE} openid email"
OAUTH_STATE_TTL_MINUTES = 10


class OAuthConfigError(RuntimeError):
    """Raised when required Google OAuth environment variables are missing."""


class OAuthFlowError(ValueError):
    """Raised when OAuth state validation, PKCE, or code exchange fails."""


def _get_google_oauth_config() -> tuple[str, str, str]:
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "").strip()
    if not client_id or not client_secret or not redirect_uri:
        raise OAuthConfigError(
            "Google OAuth is not configured (GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REDIRECT_URI required)"
        )
    return client_id, client_secret, redirect_uri


def _hash_state(raw_state: str) -> str:
    return hashlib.sha256(raw_state.encode("utf-8")).hexdigest()


def _pkce_challenge(code_verifier: str) -> str:
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def start_gmail_oauth(
    *,
    user_id: str,
    workspace_id: str,
    actor_label: str,
) -> str:
    """Create a single-use PKCE OAuth state bound to (user_id, workspace_id) and return Google consent URL."""
    client_id, _client_secret, redirect_uri = _get_google_oauth_config()

    raw_state = secrets.token_urlsafe(32)
    code_verifier = secrets.token_urlsafe(64)
    code_challenge = _pkce_challenge(code_verifier)
    encrypted_verifier = encrypt_secret(code_verifier)

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=OAUTH_STATE_TTL_MINUTES)

    with get_session() as session:
        session.add(
            OAuthStateModel(
                id=str(uuid4()),
                state_hash=_hash_state(raw_state),
                workspace_id=workspace_id,
                user_id=user_id,
                provider="gmail",
                encrypted_code_verifier=encrypted_verifier,
                redirect_uri=redirect_uri,
                created_at=now.isoformat(),
                expires_at=expires_at.isoformat(),
                consumed_at=None,
            )
        )

    log_event(
        task_id=None,
        tool_name="integration:gmail:oauth",
        decision="GMAIL_OAUTH_STARTED",
        reason=f"Initiated Gmail OAuth flow by {actor_label}",
        workspace_id=workspace_id,
    )

    params = urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": GOOGLE_OAUTH_SCOPES,
            "state": raw_state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "true",
        }
    )
    return f"{GOOGLE_AUTH_URL}?{params}"


def complete_gmail_oauth(
    *,
    state: str | None,
    code: str | None,
    error: str | None = None,
    http_client_factory: Callable[[], httpx.Client] | None = None,
) -> IntegrationPublic:
    """
    Validate & atomically consume OAuth state, exchange authorization code with PKCE,
    fetch Google account email, encrypt tokens, and upsert WorkspaceIntegrationModel.
    """
    if not state or not state.strip():
        raise OAuthFlowError("Missing OAuth state parameter")

    client_id, client_secret, _configured_redirect = _get_google_oauth_config()
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    state_digest = _hash_state(state.strip())

    with get_session() as session:
        row = session.execute(
            select(OAuthStateModel).where(OAuthStateModel.state_hash == state_digest)
        ).scalar_one_or_none()
        if row is None or row.provider != "gmail":
            raise OAuthFlowError("Invalid OAuth state")

        workspace_id = row.workspace_id
        user_id = row.user_id
        redirect_uri = row.redirect_uri

        if row.consumed_at is not None:
            log_event(
                task_id=None,
                tool_name="integration:gmail:oauth",
                decision="GMAIL_OAUTH_FAILED",
                reason="OAuth state replay rejected",
                workspace_id=workspace_id,
            )
            raise OAuthFlowError("OAuth state has already been used")

        if row.expires_at <= now_iso:
            row.consumed_at = now_iso
            log_event(
                task_id=None,
                tool_name="integration:gmail:oauth",
                decision="GMAIL_OAUTH_FAILED",
                reason="OAuth state expired",
                workspace_id=workspace_id,
            )
            raise OAuthFlowError("OAuth state has expired")

        # Atomically consume state before external network calls
        res = session.execute(
            update(OAuthStateModel)
            .where(OAuthStateModel.id == row.id)
            .where(OAuthStateModel.consumed_at.is_(None))
            .values(consumed_at=now_iso)
        )
        if (res.rowcount or 0) != 1:
            raise OAuthFlowError("OAuth state has already been used")

        code_verifier = decrypt_secret(row.encrypted_code_verifier)

    if error:
        log_event(
            task_id=None,
            tool_name="integration:gmail:oauth",
            decision="GMAIL_OAUTH_FAILED",
            reason=f"Google OAuth returned error: {error}",
            workspace_id=workspace_id,
        )
        raise OAuthFlowError(f"Google OAuth authorization failed: {error}")

    if not code or not code.strip():
        log_event(
            task_id=None,
            tool_name="integration:gmail:oauth",
            decision="GMAIL_OAUTH_FAILED",
            reason="Missing authorization code in OAuth callback",
            workspace_id=workspace_id,
        )
        raise OAuthFlowError("Missing authorization code")

    factory = http_client_factory or (lambda: httpx.Client(timeout=httpx.Timeout(10.0)))
    try:
        with factory() as client:
            token_resp = client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "code": code.strip(),
                    "code_verifier": code_verifier,
                    "grant_type": "authorization_code",
                    "redirect_uri": redirect_uri,
                },
            )
            if token_resp.status_code != 200:
                raise OAuthFlowError("Failed to exchange authorization code with Google")

            token_data: dict[str, Any] = token_resp.json()
            access_token = token_data.get("access_token")
            if not isinstance(access_token, str) or not access_token:
                raise OAuthFlowError("Google token response missing access_token")

            refresh_token = token_data.get("refresh_token")
            expires_in = token_data.get("expires_in")
            granted_scope_str = str(token_data.get("scope") or GMAIL_READONLY_SCOPE)
            granted_scopes = [s for s in granted_scope_str.split() if s]

            if GMAIL_READONLY_SCOPE not in granted_scopes:
                raise OAuthFlowError("Required Gmail read-only scope was not granted")

            userinfo_resp = client.get(
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if userinfo_resp.status_code != 200:
                raise OAuthFlowError("Failed to retrieve Google account identity")

            email = userinfo_resp.json().get("email")
            if not isinstance(email, str) or "@" not in email:
                raise OAuthFlowError("Google account email not available")
            norm_email = email.strip().lower()
    except OAuthFlowError as exc:
        log_event(
            task_id=None,
            tool_name="integration:gmail:oauth",
            decision="GMAIL_OAUTH_FAILED",
            reason=str(exc),
            workspace_id=workspace_id,
        )
        raise
    except httpx.HTTPError:
        log_event(
            task_id=None,
            tool_name="integration:gmail:oauth",
            decision="GMAIL_OAUTH_FAILED",
            reason="Network error communicating with Google OAuth",
            workspace_id=workspace_id,
        )
        raise OAuthFlowError("Network error communicating with Google OAuth")

    token_expires_at = (
        (now + timedelta(seconds=int(expires_in))).isoformat()
        if isinstance(expires_in, (int, float))
        else None
    )
    enc_access = encrypt_secret(access_token)
    enc_refresh = (
        encrypt_secret(refresh_token)
        if isinstance(refresh_token, str) and refresh_token.strip()
        else None
    )

    with get_session() as session:
        existing = session.execute(
            select(WorkspaceIntegrationModel).where(
                WorkspaceIntegrationModel.workspace_id == workspace_id,
                WorkspaceIntegrationModel.provider == "gmail",
                WorkspaceIntegrationModel.external_account_email == norm_email,
            )
        ).scalar_one_or_none()

        if existing is not None:
            existing.encrypted_access_token = enc_access
            # Preserve valid stored refresh token if Google omits refresh_token on re-consent
            if enc_refresh is not None:
                existing.encrypted_refresh_token = enc_refresh
            existing.scopes = json.dumps(granted_scopes)
            existing.token_expires_at = token_expires_at
            existing.status = "ACTIVE"
            existing.updated_at = now_iso
            session.flush()
            public_record = _to_public(existing)
        else:
            record = WorkspaceIntegrationModel(
                id=str(uuid4()),
                workspace_id=workspace_id,
                provider="gmail",
                external_account_email=norm_email,
                encrypted_access_token=enc_access,
                encrypted_refresh_token=enc_refresh,
                scopes=json.dumps(granted_scopes),
                token_expires_at=token_expires_at,
                status="ACTIVE",
                created_by_user_id=user_id,
                created_at=now_iso,
                updated_at=now_iso,
            )
            session.add(record)
            session.flush()
            public_record = _to_public(record)

    log_event(
        task_id=None,
        tool_name="integration:gmail:oauth",
        decision="GMAIL_CONNECTED",
        reason=f"Connected Gmail account {norm_email}",
        workspace_id=workspace_id,
    )
    return public_record
