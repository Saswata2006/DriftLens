"""Strict Host validation around Starlette's pinned TrustedHostMiddleware."""

from __future__ import annotations

from starlette._utils import parse_host_header
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import PlainTextResponse
from starlette.types import Receive, Scope, Send

LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "[::1]", "backend"})


def validate_allowed_hosts(hosts: list[str]) -> list[str]:
    """Limit overrides to known loopback names and the Compose service name."""
    normalized = [host.lower() for host in hosts]
    if not normalized or any(host not in LOCAL_HOSTS for host in normalized):
        raise ValueError("Allowed hosts must be nonempty and limited to local deployment names")
    return normalized


class StrictTrustedHostMiddleware(TrustedHostMiddleware):
    """Reject duplicate Hosts and invalid ports before Starlette's host allowlist."""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket"):
            hosts = [
                value.decode("latin-1")
                for key, value in scope.get("headers", [])
                if key.lower() == b"host"
            ]
            parsed = parse_host_header(hosts[0]) if len(hosts) == 1 else None
            if parsed is None or not parsed.is_valid_port:
                await PlainTextResponse("Invalid host header", status_code=400)(
                    scope, receive, send
                )
                return
        await super().__call__(scope, receive, send)
