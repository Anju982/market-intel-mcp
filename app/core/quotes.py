"""The live quote handed to the AI analyst alongside a symbol."""

import asyncio
from typing import Any

from app.core import yfinance as yf_core
from app.core.historical import to_yahoo_ticker


async def get_quote_metrics(symbol: str) -> dict[str, Any]:
    """Quote for a Yahoo ticker or SYMBOL_MAP key. Empty when there is none."""
    info = await asyncio.to_thread(yf_core.get_ticker_info, to_yahoo_ticker(symbol))
    if not info or info.get("last_price") is None:
        return {}
    return {
        "price": info["last_price"],
        "previous_close": info.get("previous_close"),
        "change_pct": info.get("change_pct"),
        "currency": info.get("currency"),
    }
