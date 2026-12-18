import logging
from typing import Any, Dict, Optional

from app.mcp.tools import MCP_TOOLS, call_mcp_tool

logger = logging.getLogger(__name__)

MCP_PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "market-tracker-mcp", "version": "1.0.0"}


def _rpc_result(req_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _rpc_error(req_id: Any, code: int, message: str) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


async def handle_mcp_message(
    message: Dict[str, Any],
    news_store: Any = None,
    price_store: Any = None,
) -> Optional[Dict[str, Any]]:
    """Handle a single JSON-RPC 2.0 MCP message. Returns None for notifications."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return _rpc_error(message.get("id") if isinstance(message, dict) else None, -32600, "Invalid Request")

    method = message.get("method")
    req_id = message.get("id")
    params = message.get("params") or {}

    if not method or not isinstance(method, str):
        return _rpc_error(req_id, -32600, "Invalid Request: missing method")

    # Notifications have no id (or explicitly notifications/*) and expect no JSON-RPC response body
    if method.startswith("notifications/") or req_id is None:
        return None

    if method == "initialize":
        client_version = params.get("protocolVersion") if isinstance(params, dict) else None
        return _rpc_result(
            req_id,
            {
                "protocolVersion": client_version or MCP_PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": SERVER_INFO,
            },
        )

    if method == "ping":
        return _rpc_result(req_id, {})

    if method == "tools/list":
        return _rpc_result(req_id, {"tools": MCP_TOOLS})

    if method == "tools/call":
        tool_name = params.get("name") if isinstance(params, dict) else None
        tool_args = params.get("arguments") if isinstance(params, dict) else {}
        if not tool_name:
            return _rpc_error(req_id, -32602, "Invalid params: missing tool name")

        content, is_error = await call_mcp_tool(
            name=tool_name,
            arguments=tool_args,
            news_store=news_store,
            price_store=price_store,
        )
        return _rpc_result(req_id, {"content": content, "isError": is_error})

    return _rpc_error(req_id, -32601, f"Method not found: {method}")
