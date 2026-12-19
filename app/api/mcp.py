"""MCP (Model Context Protocol) routes for Hermes Agent over streamable HTTP.

The stdio transport for the same tool set lives in app/mcp/server.py.
"""

import hmac
import logging
import os

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from app.api.deps import news_store, price_store
from app.mcp import MCP_TOOLS, handle_mcp_message
from app.mcp.protocol import SERVER_INFO

logger = logging.getLogger(__name__)

router = APIRouter(tags=["mcp"])

PARSE_ERROR = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}


def verify_mcp_auth(request: Request) -> None:
    """Enforce the optional bearer token guarding the MCP endpoint.

    When HERMES_MCP_TOKEN is unset the endpoint is open, which is the intended
    default for localhost use. Set it before exposing the port on a LAN.
    """
    expected_token = os.getenv("HERMES_MCP_TOKEN", "").strip()
    if not expected_token:
        return

    auth_header = request.headers.get("Authorization", "")
    prefix = "Bearer "
    provided = auth_header[len(prefix) :].strip() if auth_header.startswith(prefix) else ""
    if not provided or not hmac.compare_digest(provided, expected_token):
        raise HTTPException(status_code=401, detail="Invalid or missing MCP bearer token")


@router.get("/mcp")
async def mcp_info(request: Request):
    """MCP discovery endpoint for Hermes Agent."""
    verify_mcp_auth(request)
    return {
        "name": SERVER_INFO["name"],
        "version": SERVER_INFO["version"],
        "transport": "streamable-http",
        "endpoint": "/mcp",
        "tools_count": len(MCP_TOOLS),
    }


@router.get("/mcp/tools")
async def mcp_list_tools(request: Request):
    """List MCP tool definitions."""
    verify_mcp_auth(request)
    return {"tools": MCP_TOOLS}


@router.post("/mcp")
async def mcp_endpoint(request: Request):
    """Streamable HTTP JSON-RPC 2.0 MCP endpoint for Hermes Agent."""
    verify_mcp_auth(request)
    try:
        payload = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content=PARSE_ERROR)

    # A batch of notifications yields no responses, which JSON-RPC says must
    # produce an empty body rather than an empty array.
    if isinstance(payload, list):
        responses = []
        for item in payload:
            res = await handle_mcp_message(item, news_store=news_store, price_store=price_store)
            if res is not None:
                responses.append(res)
        if not responses:
            return Response(status_code=202)
        return JSONResponse(content=responses)

    res = await handle_mcp_message(payload, news_store=news_store, price_store=price_store)
    if res is None:
        return Response(status_code=202)
    return JSONResponse(content=res)
