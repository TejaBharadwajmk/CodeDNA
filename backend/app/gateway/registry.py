from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from app.database.db import get_all_notes, save_note
from app.gateway.tools_db import query_database, validate_query_database
from app.gateway.tools_http import http_fetch, validate_http_fetch_arguments
from app.integrations.gmail_client import (
    gmail_get_message,
    gmail_list_messages,
    validate_gmail_get_message,
    validate_gmail_list_messages,
)


def validate_list_notes(arguments: dict[str, Any]) -> None:
    if arguments:
        raise ValueError("list_notes does not accept arguments")


def list_notes(arguments: dict[str, Any], workspace_id: str | None = None) -> dict[str, Any]:
    validate_list_notes(arguments)
    notes = get_all_notes(workspace_id=workspace_id, filter_workspace=workspace_id is not None)
    return {
        "notes": notes,
        "count": len(notes),
    }


def validate_create_note(arguments: dict[str, Any]) -> str:
    if not isinstance(arguments, dict):
        raise ValueError("Arguments must be an object")

    extra_keys = set(arguments.keys()) - {"content"}
    if extra_keys:
        raise ValueError(f"Unsupported arguments for create_note: {sorted(extra_keys)}")

    content = arguments.get("content")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("A non-empty content string is required")

    if len(content) > 2000:
        raise ValueError("Note exceeds maximum length")

    return content


def create_note(arguments: dict[str, Any], workspace_id: str | None = None) -> dict[str, Any]:
    content = validate_create_note(arguments)
    note = {
        "id": str(uuid4()),
        "content": content,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    save_note(note, workspace_id=workspace_id)
    return {
        "message": "Note created successfully",
        "note": note,
    }


TOOL_REGISTRY: dict[str, dict[str, Any]] = {
    "list_notes": {
        "required_scope": "notes:read",
        "description": "List all stored notes.",
        "validator": validate_list_notes,
        "handler": list_notes,
    },
    "create_note": {
        "required_scope": "notes:write",
        "description": "Create a new note entry.",
        "validator": validate_create_note,
        "handler": create_note,
    },
    "query_database": {
        "required_scope": "db:read",
        "description": "Run a read-only SQL SELECT query against allowed tables.",
        "validator": validate_query_database,
        "handler": query_database,
    },
    "http_fetch": {
        "required_scope": "http:fetch",
        "description": "Perform a bounded GET/HEAD request to an allowlisted external domain.",
        "validator": validate_http_fetch_arguments,
        "handler": http_fetch,
    },
    "gmail_list_messages": {
        "required_scope": "gmail:read",
        "description": "List Gmail message IDs and thread IDs from the workspace's connected Gmail account.",
        "validator": validate_gmail_list_messages,
        "handler": gmail_list_messages,
    },
    "gmail_get_message": {
        "required_scope": "gmail:read",
        "description": "Retrieve Gmail message metadata and snippet (read-only, no attachments).",
        "validator": validate_gmail_get_message,
        "handler": gmail_get_message,
    },
}


def list_registered_tools() -> list[dict[str, str]]:
    """Return public metadata for all registered gateway tools."""
    return [
        {
            "name": name,
            "required_scope": meta["required_scope"],
            "description": meta["description"],
        }
        for name, meta in TOOL_REGISTRY.items()
    ]
