"""stdio transport: `python -m app.mcp.server`."""

import asyncio
import logging
import os
import sys

from dotenv import load_dotenv
from mcp.server.stdio import stdio_server

from app.internal.news_store import NewsStore
from app.internal.prices_store import PricesStore
from app.mcp.protocol import build_server


async def serve() -> None:
    server = build_server(news_store=NewsStore(api_token=os.getenv("FinHubAPI") or ""), price_store=PricesStore())
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def main() -> None:
    # MCP stdio requires stdout to contain only JSON-RPC frames; direct all logs to stderr.
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        stream=sys.stderr,
    )
    # httpx logs full request URLs at INFO, which can include credentials.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    load_dotenv()
    asyncio.run(serve())


if __name__ == "__main__":
    main()
