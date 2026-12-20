import re
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import httpx
from sqlalchemy import select

from app.database.models import WorkspaceIntegrationModel
from app.database.session import get_session
from app.integrations.gmail_oauth import (
    GOOGLE_TOKEN_URL,
    _get_google_oauth_config,
)
from app.security.crypto import decrypt_secret, encrypt_secret

GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"
MAX_GMAIL_PAGE_SIZE = 25
_MESSAGE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
_SAFE_METADATA_HEADERS = ("From", "To", "Subject", "Date")


class GmailIntegrationError(PermissionError):
    """Raised when workspace Gmail integration is missing, revoked, or unauthorized."""


class GmailAPIError(RuntimeError):
    """Raised when Google Gmail API returns an error or rate limit."""


def _is_token_expired(token_expires_at: str | None) -> bool:
    if not token_expires_at:
        return False
    try:
        exp = datetime.fromisoformat(token_expires_at)
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        return exp <= datetime.now(timezone.utc) + timedelta(seconds=60)
    except ValueError:
        return False


def get_workspace_gmail_access_token(
    workspace_id: str | None,
    http_client_factory: Callable[[], httpx.Client] | None = None,
) -> str:
    """
    Retrieve and decrypt the active Gmail access token for `workspace_id`.
    Automatically refreshes expired access tokens using the stored refresh token.
    """
    if not workspace_id:
        raise GmailIntegrationError("Workspace context is required for Gmail tools")

    with get_session() as session:
        row = session.execute(
            select(WorkspaceIntegrationModel).where(
                WorkspaceIntegrationModel.workspace_id == workspace_id,
                WorkspaceIntegrationModel.provider == "gmail",
                WorkspaceIntegrationModel.status == "ACTIVE",
            )
        ).scalar_one_or_none()
        if row is None:
            raise GmailIntegrationError("No active Gmail integration connected for this workspace")

        if not _is_token_expired(row.token_expires_at):
            return decrypt_secret(row.encrypted_access_token)

        if not row.encrypted_refresh_token:
            raise GmailIntegrationError(
                "Gmail access token expired and no refresh token is available; please reconnect Gmail"
            )

        refresh_token = decrypt_secret(row.encrypted_refresh_token)
        integration_id = row.id

    client_id, client_secret, _redirect = _get_google_oauth_config()
    factory = http_client_factory or (lambda: httpx.Client(timeout=httpx.Timeout(10.0)))

    try:
        with factory() as client:
            resp = client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
            )
    except httpx.HTTPError as exc:
        raise GmailAPIError("Network error refreshing Gmail access token") from exc

    if resp.status_code in (400, 401):
        with get_session() as session:
            target = session.get(WorkspaceIntegrationModel, integration_id)
            if target is not None:
                target.status = "REVOKED"
                target.updated_at = datetime.now(timezone.utc).isoformat()
        raise GmailIntegrationError("Gmail refresh token was revoked or expired; please reconnect Gmail")

    if resp.status_code != 200:
        raise GmailAPIError(f"Failed to refresh Gmail access token (HTTP {resp.status_code})")

    token_data = resp.json()
    new_access_token = token_data.get("access_token")
    if not isinstance(new_access_token, str) or not new_access_token:
        raise GmailAPIError("Google refresh response missing access_token")

    expires_in = token_data.get("expires_in")
    now = datetime.now(timezone.utc)
    new_expires_at = (
        (now + timedelta(seconds=int(expires_in))).isoformat()
        if isinstance(expires_in, (int, float))
        else None
    )

    with get_session() as session:
        target = session.get(WorkspaceIntegrationModel, integration_id)
        if target is not None:
            target.encrypted_access_token = encrypt_secret(new_access_token)
            if new_expires_at is not None:
                target.token_expires_at = new_expires_at
            target.updated_at = now.isoformat()

    return new_access_token


def validate_gmail_list_messages(arguments: dict[str, Any]) -> tuple[int, str | None, str | None]:
    if not isinstance(arguments, dict):
        raise ValueError("Arguments must be an object")
    extra = set(arguments.keys()) - {"max_results", "query", "page_token"}
    if extra:
        raise ValueError(f"Unsupported arguments for gmail_list_messages: {sorted(extra)}")

    max_results = arguments.get("max_results", 10)
    if not isinstance(max_results, int) or isinstance(max_results, bool) or max_results < 1 or max_results > MAX_GMAIL_PAGE_SIZE:
        raise ValueError(f"max_results must be an integer between 1 and {MAX_GMAIL_PAGE_SIZE}")

    query = arguments.get("query")
    if query is not None:
        if not isinstance(query, str) or len(query) > 500:
            raise ValueError("query must be a string up to 500 characters")
        query = query.strip() or None

    page_token = arguments.get("page_token")
    if page_token is not None:
        if not isinstance(page_token, str) or len(page_token) > 256:
            raise ValueError("page_token must be a valid string")
        page_token = page_token.strip() or None

    return max_results, query, page_token


def gmail_list_messages(
    arguments: dict[str, Any],
    workspace_id: str | None = None,
    http_client_factory: Callable[[], httpx.Client] | None = None,
) -> dict[str, Any]:
    """List Gmail message IDs and thread IDs for the workspace's connected Gmail account."""
    max_results, query, page_token = validate_gmail_list_messages(arguments)
    access_token = get_workspace_gmail_access_token(
        workspace_id, http_client_factory=http_client_factory
    )

    params: dict[str, Any] = {"maxResults": max_results}
    if query:
        params["q"] = query
    if page_token:
        params["pageToken"] = page_token

    factory = http_client_factory or (lambda: httpx.Client(timeout=httpx.Timeout(10.0)))
    try:
        with factory() as client:
            resp = client.get(
                f"{GMAIL_API_BASE}/messages",
                params=params,
                headers={"Authorization": f"Bearer {access_token}"},
            )
    except httpx.HTTPError as exc:
        raise GmailAPIError("Network error calling Gmail API") from exc

    if resp.status_code == 429:
        raise GmailAPIError("Gmail API rate limit exceeded; please retry later")
    if resp.status_code in (401, 403):
        raise GmailIntegrationError("Gmail API rejected credentials or permissions")
    if resp.status_code != 200:
        raise GmailAPIError(f"Gmail API error (HTTP {resp.status_code})")

    data = resp.json()
    messages = [
        {"id": m.get("id"), "threadId": m.get("threadId")}
        for m in data.get("messages", [])
        if isinstance(m, dict)
    ]
    return {
        "messages": messages,
        "count": len(messages),
        "nextPageToken": data.get("nextPageToken"),
        "resultSizeEstimate": data.get("resultSizeEstimate", len(messages)),
    }


def validate_gmail_get_message(arguments: dict[str, Any]) -> str:
    if not isinstance(arguments, dict):
        raise ValueError("Arguments must be an object")
    extra = set(arguments.keys()) - {"message_id"}
    if extra:
        raise ValueError(f"Unsupported arguments for gmail_get_message: {sorted(extra)}")

    message_id = arguments.get("message_id")
    if not isinstance(message_id, str) or not _MESSAGE_ID_RE.match(message_id.strip()):
        raise ValueError("A valid alphanumeric message_id is required")
    return message_id.strip()


def gmail_get_message(
    arguments: dict[str, Any],
    workspace_id: str | None = None,
    http_client_factory: Callable[[], httpx.Client] | None = None,
) -> dict[str, Any]:
    """Retrieve Gmail message metadata and snippet (no full body or attachments)."""
    message_id = validate_gmail_get_message(arguments)
    access_token = get_workspace_gmail_access_token(
        workspace_id, http_client_factory=http_client_factory
    )

    factory = http_client_factory or (lambda: httpx.Client(timeout=httpx.Timeout(10.0)))
    try:
        with factory() as client:
            resp = client.get(
                f"{GMAIL_API_BASE}/messages/{message_id}",
                params=[
                    ("format", "metadata"),
                    *[("metadataHeaders", h) for h in _SAFE_METADATA_HEADERS],
                ],
                headers={"Authorization": f"Bearer {access_token}"},
            )
    except httpx.HTTPError as exc:
        raise GmailAPIError("Network error calling Gmail API") from exc

    if resp.status_code == 404:
        raise KeyError(f"Gmail message not found: {message_id}")
    if resp.status_code == 429:
        raise GmailAPIError("Gmail API rate limit exceeded; please retry later")
    if resp.status_code in (401, 403):
        raise GmailIntegrationError("Gmail API rejected credentials or permissions")
    if resp.status_code != 200:
        raise GmailAPIError(f"Gmail API error (HTTP {resp.status_code})")

    data = resp.json()
    raw_headers = data.get("payload", {}).get("headers", [])
    headers_map = {
        h.get("name"): h.get("value")
        for h in raw_headers
        if isinstance(h, dict) and h.get("name") in _SAFE_METADATA_HEADERS
    }
    return {
        "id": data.get("id"),
        "threadId": data.get("threadId"),
        "labelIds": data.get("labelIds", []),
        "snippet": data.get("snippet", ""),
        "headers": headers_map,
    }
