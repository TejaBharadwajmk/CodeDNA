import os
from dataclasses import dataclass, field
from typing import Literal


def _parse_bool(raw: str | None, default: bool = False) -> bool:
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class MCPServerConfig:
    """Operator-controlled configuration for the CodeDNA MCP server."""

    task_id: str | None = None
    token: str | None = None
    gateway_url: str | None = None
    mode: Literal["direct", "http"] = "direct"
    timeout: float = 10.0
    enable_http_fetch: bool = False
    http_allowlist: tuple[str, ...] = field(default_factory=tuple)

    def __repr__(self) -> str:
        return (
            f"MCPServerConfig(task_id={self.task_id!r}, "
            f"has_token={bool(self.token)}, "
            f"mode={self.mode!r}, "
            f"gateway_url={self.gateway_url!r}, "
            f"enable_http_fetch={self.enable_http_fetch})"
        )

    def is_http_fetch_enabled(self) -> bool:
        """http_fetch is disabled unless explicitly enabled AND configured with a non-empty allowlist."""
        return bool(self.enable_http_fetch and any(item.strip() for item in self.http_allowlist))

    @classmethod
    def from_env(cls) -> "MCPServerConfig":
        gateway_url = os.getenv("CODEDNA_GATEWAY_URL")
        mode_raw = os.getenv("CODEDNA_MCP_MODE")
        mode: Literal["direct", "http"]
        if mode_raw in ("direct", "http"):
            mode = mode_raw  # type: ignore[assignment]
        else:
            mode = "http" if gateway_url else "direct"

        raw_allowlist = os.getenv("CODEDNA_HTTP_ALLOWLIST", "")
        allowlist = tuple(d.strip().lower() for d in raw_allowlist.split(",") if d.strip())

        timeout_raw = os.getenv("CODEDNA_TIMEOUT", "10.0")
        try:
            timeout = float(timeout_raw)
        except ValueError:
            timeout = 10.0

        return cls(
            task_id=os.getenv("CODEDNA_TASK_ID") or None,
            token=os.getenv("CODEDNA_TOKEN") or None,
            gateway_url=gateway_url or None,
            mode=mode,
            timeout=timeout,
            enable_http_fetch=_parse_bool(os.getenv("CODEDNA_MCP_ENABLE_HTTP_FETCH"), default=False),
            http_allowlist=allowlist,
        )
