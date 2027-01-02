"""The MCP server object shared by the HTTP and stdio transports.

The official SDK handles the protocol, including version negotiation for both
current and handshake-era clients. This module only connects it to the tools.
"""

import json
from typing import Any

from mcp import MCPError, types
from mcp.server import Server, ServerRequestContext

from app import __version__
from app.mcp.tools import MCP_TOOLS, call_mcp_tool

SERVER_NAME = "market-tracker-mcp"


def build_server(news_store: Any = None, price_store: Any = None) -> Server:
    """Create an MCP server whose tools read the given stores."""

    async def list_tools(
        _ctx: ServerRequestContext, _params: types.PaginatedRequestParams | None
    ) -> types.ListToolsResult:
        return types.ListToolsResult(tools=[types.Tool.model_validate(tool) for tool in MCP_TOOLS])

    async def call_tool(_ctx: ServerRequestContext, params: types.CallToolRequestParams) -> types.CallToolResult:
        if params.name not in {tool["name"] for tool in MCP_TOOLS}:
            raise MCPError(code=types.INVALID_PARAMS, message=f"Unknown tool: {params.name}")
        content, is_error = await call_mcp_tool(
            params.name, params.arguments, news_store=news_store, price_store=price_store
        )
        result = {"content": content, "isError": is_error}
        if not is_error:
            # Every successful tool result starts with its payload as JSON text.
            result["structuredContent"] = json.loads(content[0]["text"])
        return types.CallToolResult.model_validate(result)

    return Server(SERVER_NAME, version=__version__, on_list_tools=list_tools, on_call_tool=call_tool)
