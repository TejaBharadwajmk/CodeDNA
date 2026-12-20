import ipaddress
import os
import socket
from typing import Any, Callable
from urllib.parse import urljoin, urlparse, urlunparse

import httpx

DEFAULT_HTTP_ALLOWLIST: tuple[str, ...] = ()
PERMITTED_HTTP_METHODS = frozenset({"GET", "HEAD"})
MAX_URL_LENGTH = 2048
MAX_REDIRECTS = 3
REQUEST_TIMEOUT_SECONDS = 5.0
MAX_RESPONSE_BYTES = 65_536

_BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "ip6-localhost",
        "ip6-loopback",
        "metadata.google.internal",
        "metadata",
    }
)
_BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".arpa")


def get_http_allowlist() -> set[str]:
    """Return normalized allowed domains from CODEDNA_HTTP_ALLOWLIST (empty/disabled by default)."""
    raw = os.getenv("CODEDNA_HTTP_ALLOWLIST")
    if raw is not None:
        domains = {item.strip().lower().rstrip(".") for item in raw.split(",") if item.strip()}
        return domains
    return set(DEFAULT_HTTP_ALLOWLIST)


def _is_ip_blocked(ip_str: str) -> bool:
    clean = ip_str.split("%", 1)[0]
    ip_obj = ipaddress.ip_address(clean)
    return bool(
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_reserved
        or ip_obj.is_multicast
        or ip_obj.is_unspecified
        or not ip_obj.is_global
    )


def _matches_allowlist(hostname: str, allowlist: set[str]) -> bool:
    for pattern in allowlist:
        norm = pattern.strip().lower().rstrip(".")
        if not norm:
            continue
        if norm.startswith("*."):
            suffix = norm[2:]
            if hostname == suffix or hostname.endswith("." + suffix):
                return True
        elif hostname == norm or hostname.endswith("." + norm):
            return True
    return False


def validate_and_resolve_outbound_url(
    url: str,
    allowlist: set[str] | None = None,
    resolver: Callable[..., list[Any]] = socket.getaddrinfo,
) -> tuple[str, str, str]:
    """
    Validate scheme, domain allowlist, literal IPs, and DNS resolution against SSRF.

    Returns `(normalized_url, hostname, pinned_ip)` so the actual TCP socket
    connects directly to `pinned_ip` without a second DNS lookup (mitigating DNS rebinding).
    """
    if not isinstance(url, str) or not url.strip():
        raise ValueError("A non-empty url string is required")

    if len(url) > MAX_URL_LENGTH:
        raise ValueError("URL exceeds maximum allowed length")

    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only http and https URLs are permitted")

    if parsed.username is not None or parsed.password is not None:
        raise ValueError("URLs containing credentials are not permitted")

    if not parsed.hostname:
        raise ValueError("URL must include a valid hostname")

    hostname = parsed.hostname.lower().rstrip(".")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)

    if hostname in _BLOCKED_HOSTNAMES or hostname.endswith(_BLOCKED_SUFFIXES):
        raise PermissionError(f"Outbound access to internal hostname '{hostname}' is blocked")

    try:
        ipaddress.ip_address(hostname)
        is_ip_literal = True
    except ValueError:
        is_ip_literal = False

    if is_ip_literal:
        if _is_ip_blocked(hostname):
            raise PermissionError(f"Outbound access to private/reserved IP '{hostname}' is blocked")
        raise PermissionError("Direct IP address URLs are not permitted; use an allowlisted domain")

    active_allowlist = allowlist if allowlist is not None else get_http_allowlist()
    if not _matches_allowlist(hostname, active_allowlist):
        raise PermissionError(f"Domain '{hostname}' is not in the outbound allowlist")

    try:
        addr_info = resolver(hostname, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise PermissionError(f"DNS resolution failed for '{hostname}': {exc}") from exc

    if not addr_info:
        raise PermissionError(f"DNS resolution returned no addresses for '{hostname}'")

    pinned_ip: str | None = None
    for entry in addr_info:
        sockaddr = entry[4]
        resolved_ip = sockaddr[0]
        if _is_ip_blocked(resolved_ip):
            raise PermissionError(
                f"DNS resolution for '{hostname}' resolved to blocked IP '{resolved_ip}'"
            )
        if pinned_ip is None:
            pinned_ip = resolved_ip

    assert pinned_ip is not None
    return parsed.geturl(), hostname, pinned_ip


def validate_outbound_url(
    url: str,
    allowlist: set[str] | None = None,
    resolver: Callable[..., list[Any]] = socket.getaddrinfo,
) -> str:
    """Backward-compatible wrapper returning only the validated URL."""
    safe_url, _host, _ip = validate_and_resolve_outbound_url(
        url, allowlist=allowlist, resolver=resolver
    )
    return safe_url


def _build_pinned_request_target(url: str, hostname: str, pinned_ip: str) -> tuple[str, dict[str, str], dict[str, Any]]:
    """
    Rewrite URL netloc to `pinned_ip` and supply `Host` header + TLS `sni_hostname`
    so the connection is pinned to the validated IP while preserving TLS verification.
    """
    parsed = urlparse(url)
    ip_host = f"[{pinned_ip}]" if ":" in pinned_ip else pinned_ip
    netloc = f"{ip_host}:{parsed.port}" if parsed.port else ip_host
    pinned_url = urlunparse(parsed._replace(netloc=netloc))
    host_header = f"{hostname}:{parsed.port}" if parsed.port else hostname
    headers = {"Host": host_header}
    extensions: dict[str, Any] = {"sni_hostname": hostname} if parsed.scheme == "https" else {}
    return pinned_url, headers, extensions


def validate_http_fetch_arguments(
    arguments: dict[str, Any],
    resolver: Callable[..., list[Any]] = socket.getaddrinfo,
) -> tuple[str, str]:
    """Validate http_fetch arguments (method + SSRF-safe URL)."""
    if not isinstance(arguments, dict):
        raise ValueError("Arguments must be an object")

    extra_keys = set(arguments.keys()) - {"url", "method"}
    if extra_keys:
        raise ValueError(f"Unsupported arguments for http_fetch: {sorted(extra_keys)}")

    method_raw = arguments.get("method", "GET")
    if not isinstance(method_raw, str):
        raise ValueError("HTTP method must be a string")
    method = method_raw.strip().upper()
    if method not in PERMITTED_HTTP_METHODS:
        raise ValueError(
            f"HTTP method '{method}' is not permitted; allowed: {sorted(PERMITTED_HTTP_METHODS)}"
        )

    url = arguments.get("url")
    safe_url = validate_outbound_url(url, resolver=resolver)
    return method, safe_url


def http_fetch(
    arguments: dict[str, Any],
    client_factory: Callable[..., httpx.Client] | None = None,
    resolver: Callable[..., list[Any]] = socket.getaddrinfo,
) -> dict[str, Any]:
    """Perform a bounded, DNS-pinned, SSRF-protected outbound HTTP request."""
    method, _ = validate_http_fetch_arguments(arguments, resolver=resolver)
    allowlist = get_http_allowlist()
    current_url, hostname, pinned_ip = validate_and_resolve_outbound_url(
        arguments["url"], allowlist=allowlist, resolver=resolver
    )

    factory = client_factory or (
        lambda: httpx.Client(
            follow_redirects=False,
            timeout=httpx.Timeout(REQUEST_TIMEOUT_SECONDS),
        )
    )

    with factory() as client:
        for hop in range(MAX_REDIRECTS + 1):
            pinned_url, headers, extensions = _build_pinned_request_target(
                current_url, hostname, pinned_ip
            )
            with client.stream(
                method,
                pinned_url,
                headers=headers,
                extensions=extensions,
            ) as response:
                if response.status_code in (301, 302, 303, 307, 308):
                    location = response.headers.get("location")
                    if not location:
                        raise ValueError("Redirect response missing Location header")
                    if hop >= MAX_REDIRECTS:
                        raise ValueError("Maximum number of redirects exceeded")
                    next_url = urljoin(current_url, location)
                    current_url, hostname, pinned_ip = validate_and_resolve_outbound_url(
                        next_url,
                        allowlist=allowlist,
                        resolver=resolver,
                    )
                    continue

                chunks: list[bytes] = []
                total_bytes = 0
                for chunk in response.iter_bytes():
                    total_bytes += len(chunk)
                    if total_bytes > MAX_RESPONSE_BYTES:
                        raise ValueError(
                            f"Outbound response exceeded maximum size of {MAX_RESPONSE_BYTES} bytes"
                        )
                    chunks.append(chunk)

                body_bytes = b"".join(chunks)
                encoding = response.encoding or "utf-8"
                body_text = body_bytes.decode(encoding, errors="replace")

                return {
                    "url": current_url,
                    "pinned_ip": pinned_ip,
                    "method": method,
                    "status_code": response.status_code,
                    "content_type": response.headers.get("content-type"),
                    "bytes_read": len(body_bytes),
                    "body": body_text,
                }

    raise ValueError("Maximum number of redirects exceeded")
