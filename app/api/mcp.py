"""MCP (Model Context Protocol) routes for Hermes Agent over streamable HTTP.

The stdio transport for the same tool set lives in app/mcp/server.py.
"""

import hmac
import logging
import os
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecurityMiddleware, TransportSecuritySettings
from starlette.types import Receive, Scope, Send

from app import __version__
from app.api.deps import news_store, price_store
from app.mcp import MCP_TOOLS, SERVER_NAME, build_server

logger = logging.getLogger(__name__)

router = APIRouter(tags=["mcp"])

# Names a client on this machine or on the Compose network uses for the server.
# "market-tracker" is the service name in docker-compose.yml.
DEFAULT_ALLOWED_HOSTS = ("localhost", "127.0.0.1", "[::1]", "market-tracker")


def _expected_token() -> str:
    return os.getenv("HERMES_MCP_TOKEN", "").strip()


def verify_mcp_auth(request: Request) -> None:
    """Enforce the optional bearer token guarding the MCP endpoint.

    When HERMES_MCP_TOKEN is unset the endpoint is open, which is the intended
    default for localhost use. Set it before exposing the port on a LAN.
    """
    expected_token = _expected_token()
    if not expected_token:
        return

    auth_header = request.headers.get("Authorization", "")
    prefix = "Bearer "
    provided = auth_header[len(prefix) :].strip() if auth_header.startswith(prefix) else ""
    if not provided or not hmac.compare_digest(provided, expected_token):
        raise HTTPException(status_code=401, detail="Invalid or missing MCP bearer token")


def transport_security(request_host: str | None) -> TransportSecuritySettings:
    """Host and Origin checks that stop a web page reaching the server by DNS rebinding.

    With a token set, the caller has already proved it knows it, which a
    rebinding page cannot, so the request's own Host is accepted and LAN
    clients keep working. Origin is always checked against the known names.
    """
    extra = (host.strip() for host in os.getenv("MCP_ALLOWED_HOSTS", "").split(","))
    hosts = [*DEFAULT_ALLOWED_HOSTS, *filter(None, extra)]
    patterns = [pattern for host in hosts for pattern in (host, f"{host}:*")]
    own_host = [request_host] if request_host and _expected_token() else []
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=patterns + own_host,
        allowed_origins=[f"{scheme}://{pattern}" for scheme in ("http", "https") for pattern in patterns],
    )


@asynccontextmanager
async def mcp_session(app: FastAPI):
    """Serve POST /mcp for the life of the application.

    A session manager can only run once, so each lifespan builds its own.
    """
    manager = StreamableHTTPSessionManager(
        app=build_server(news_store=news_store, price_store=price_store),
        # The tools keep no per-client state, so there are no sessions to hold.
        stateless=True,
        json_response=True,
        # McpEndpoint checks Host and Origin itself: the allowed hosts depend on the
        # request, and the SDK settings that could express that differ between releases.
        security_settings=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    async with manager.run():
        app.state.mcp_manager = manager
        try:
            yield
        finally:
            app.state.mcp_manager = None


class McpEndpoint:
    """ASGI endpoint for POST /mcp. A class, so Starlette passes it the raw request."""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        request = Request(scope)
        verify_mcp_auth(request)
        checker = TransportSecurityMiddleware(transport_security(request.headers.get("host")))
        if rejection := await checker.validate_request(request):
            await rejection(scope, receive, send)
            return
        manager = getattr(scope["app"].state, "mcp_manager", None)
        if manager is None:
            raise HTTPException(status_code=503, detail="MCP server is not running")
        await manager.handle_request(scope, receive, send)


@router.get("/mcp")
async def mcp_info(request: Request):
    """MCP discovery endpoint for Hermes Agent."""
    verify_mcp_auth(request)
    # A client asking for a server-to-client stream must be told there is none.
    if "text/event-stream" in request.headers.get("accept", ""):
        return Response(status_code=405, headers={"Allow": "POST"})
    return JSONResponse(
        {
            "name": SERVER_NAME,
            "version": __version__,
            "transport": "streamable-http",
            "endpoint": "/mcp",
            "tools_count": len(MCP_TOOLS),
        }
    )


@router.get("/mcp/tools")
async def mcp_list_tools(request: Request):
    """List MCP tool definitions."""
    verify_mcp_auth(request)
    return {"tools": MCP_TOOLS}
