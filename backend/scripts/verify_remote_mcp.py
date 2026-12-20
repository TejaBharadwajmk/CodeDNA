import asyncio
import json
import os
import sys
import traceback

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


DEFAULT_MCP_URL = "http://127.0.0.1:8000/mcp/"


def _extract_payload(call_result) -> dict:
    structured = getattr(call_result, "structuredContent", None)
    if isinstance(structured, dict):
        return structured
    for item in getattr(call_result, "content", []) or []:
        text = getattr(item, "text", None)
        if text:
            try:
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                return {"raw_text": text}
    return {}


async def run_verification() -> int:
    token = os.getenv("CODEDNA_TOKEN", "").strip()
    if not token:
        print("ERROR: CODEDNA_TOKEN environment variable is missing or empty.", file=sys.stderr)
        return 1

    mcp_url = os.getenv("CODEDNA_MCP_URL", DEFAULT_MCP_URL).strip() or DEFAULT_MCP_URL
    headers = {"Authorization": f"Bearer {token}"}

    try:
        async with httpx2.AsyncClient(headers=headers, timeout=15.0) as http_client:
            async with streamable_http_client(mcp_url, http_client=http_client) as (
                read_stream,
                write_stream,
            ):
                async with ClientSession(read_stream, write_stream) as session:
                    init_result = await session.initialize()
                    server_name = getattr(getattr(init_result, "serverInfo", None), "name", "unknown")
                    print(f"MCP initialized: server={server_name}")

                    tools_result = await session.list_tools()
                    tool_names = [t.name for t in getattr(tools_result, "tools", [])]
                    print(f"Available tools ({len(tool_names)}): {', '.join(tool_names)}")

                    call_result = await session.call_tool("gmail_list_messages", {"max_results": 3})
                    payload = _extract_payload(call_result)
                    status = payload.get("status", "UNKNOWN")
                    result_obj = payload.get("result") if isinstance(payload.get("result"), dict) else {}
                    count = result_obj.get("count")
                    approval_id = payload.get("approval_id")
                    print(
                        "gmail_list_messages response: "
                        f"status={status}, count={count}, approval_id={approval_id}"
                    )
                    return 0 if status in {"ALLOW", "PENDING_APPROVAL"} else 2
    except httpx2.HTTPStatusError as exc:
        print(f"HTTP error: status={exc.response.status_code}", file=sys.stderr)
        return 1
    except httpx2.RequestError as exc:
        print(f"Connection/timeout error: {type(exc).__name__}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"MCP verification error: {type(exc).__name__}: {exc}", file=sys.stderr)
        traceback.print_exception(type(exc), exc, exc.__traceback__, file=sys.stderr)
        return 1


def main() -> int:
    return asyncio.run(run_verification())


if __name__ == "__main__":
    raise SystemExit(main())
