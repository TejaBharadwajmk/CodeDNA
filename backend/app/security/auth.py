import hashlib
import hmac
import json
import os
import re
from typing import Any

from fastapi import Header, HTTPException, Request

SENSITIVE_KEY_MARKERS = (
    "token",
    "password",
    "passwd",
    "secret",
    "api_key",
    "apikey",
    "authorization",
    "credential",
    "private_key",
    "cookie",
    "session",
)

_BEARER_PATTERN = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)
_MAX_PREVIEW_STR_LEN = 500


def get_configured_admin_keys() -> list[str]:
    """
    Return all active admin keys from CODEDNA_ADMIN_KEYS (comma-separated)
    and/or CODEDNA_ADMIN_KEY for zero-downtime key rotation.
    """
    keys: list[str] = []
    multi = os.getenv("CODEDNA_ADMIN_KEYS", "")
    for item in multi.split(","):
        cleaned = item.strip()
        if cleaned and cleaned not in keys:
            keys.append(cleaned)

    single = os.getenv("CODEDNA_ADMIN_KEY", "").strip()
    if single and single not in keys:
        keys.append(single)

    return keys


def require_admin(
    request: Request,
    x_admin_key: str | None = Header(default=None),
) -> str:
    """FastAPI dependency enforcing admin authentication with rotation support."""
    configured_keys = get_configured_admin_keys()

    if not configured_keys:
        raise HTTPException(
            status_code=503,
            detail="Admin key is not configured",
        )

    supplied = x_admin_key or ""
    matched = False
    for candidate in configured_keys:
        if hmac.compare_digest(supplied, candidate):
            matched = True

    if not matched:
        raise HTTPException(
            status_code=401,
            detail="Invalid admin credentials",
        )

    return "admin"


def canonical_json(data: Any) -> str:
    """Serialize arbitrary JSON-compatible data deterministically."""
    return json.dumps(
        data if data is not None else {},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def hash_arguments(arguments: dict[str, Any] | None) -> str:
    """Compute a SHA-256 hash over canonicalized tool arguments."""
    payload = canonical_json(arguments or {})
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _is_sensitive_key(key: str) -> bool:
    lowered = key.lower()
    return any(marker in lowered for marker in SENSITIVE_KEY_MARKERS)


def _redact_value(value: Any) -> Any:
    if isinstance(value, dict):
        redacted: dict[str, Any] = {}
        for k, v in value.items():
            key_str = str(k)
            if _is_sensitive_key(key_str):
                redacted[key_str] = "[REDACTED]"
            else:
                redacted[key_str] = _redact_value(v)
        return redacted

    if isinstance(value, list):
        return [_redact_value(item) for item in value]

    if isinstance(value, str):
        cleaned = _BEARER_PATTERN.sub(r"\1[REDACTED]", value)
        if len(cleaned) > _MAX_PREVIEW_STR_LEN:
            return cleaned[:_MAX_PREVIEW_STR_LEN] + "...[TRUNCATED]"
        return cleaned

    return value


def redact_arguments(arguments: dict[str, Any] | None) -> dict[str, Any]:
    """Return a copy of tool arguments with sensitive fields and tokens redacted."""
    if not arguments:
        return {}
    result = _redact_value(arguments)
    return result if isinstance(result, dict) else {"value": result}
