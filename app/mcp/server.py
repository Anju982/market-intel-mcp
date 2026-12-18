import asyncio
import json
import logging
import os
import sys
from typing import Any, TextIO

from dotenv import load_dotenv

from app.internal.news_store import NewsStore
from app.internal.prices_store import PricesStore
from app.mcp.protocol import handle_mcp_message

logger = logging.getLogger(__name__)


async def run_stdio_loop(
    stdin: TextIO = sys.stdin,
    stdout: TextIO = sys.stdout,
    news_store: Any = None,
    price_store: Any = None,
) -> None:
    """Read newline-delimited JSON-RPC 2.0 MCP frames from stdin and write responses to stdout."""
    while True:
        line = await asyncio.to_thread(stdin.readline)
        if not line:
            break
        raw = line.strip()
        if not raw:
            continue

        try:
            msg = json.loads(raw)
        except json.JSONDecodeError as e:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {e}"}}
            stdout.write(json.dumps(err) + "\n")
            stdout.flush()
            continue

        response = await handle_mcp_message(msg, news_store=news_store, price_store=price_store)
        if response is not None:
            stdout.write(json.dumps(response, default=str) + "\n")
            stdout.flush()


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

    finhub_key = os.getenv("FinHubAPI") or ""
    news_store = NewsStore(api_token=finhub_key)
    price_store = PricesStore()

    asyncio.run(run_stdio_loop(news_store=news_store, price_store=price_store))


if __name__ == "__main__":
    main()
