import logging
from typing import Any

import pandas as pd
import yfinance as yf

logger = logging.getLogger(__name__)


def get_ticker_info(symbol: str) -> dict[str, Any]:
    """
    Fetches comprehensive info for a ticker using fast_info.
    """
    try:
        ticker = yf.Ticker(symbol)
        info = ticker.fast_info

        # Extract fields safely
        data = {
            "last_price": getattr(info, "last_price", None),
            "previous_close": getattr(info, "previous_close", None),
            "market_cap": getattr(info, "market_cap", None),
            "currency": getattr(info, "currency", "USD"),
            "exchange": getattr(info, "exchange", "N/A"),
            "shares": getattr(info, "shares", None),
        }

        # Fallback for price if last_price is missing
        if data["last_price"] is None:
            hist = ticker.history(period="1d")
            if not hist.empty:
                data["last_price"] = float(hist["Close"].iloc[-1])

        # Calculate change if possible
        if data["last_price"] and data["previous_close"]:
            data["change_pct"] = ((data["last_price"] - data["previous_close"]) / data["previous_close"]) * 100
        else:
            data["change_pct"] = None

        return data
    except Exception as e:
        logger.error(f"Error fetching ticker info for {symbol}: {e}")
        return {}


def get_ticker_news(symbol: str, limit: int = 5) -> list[dict[str, Any]]:
    """
    Fetches latest news for a ticker.
    """
    try:
        ticker = yf.Ticker(symbol)
        return ticker.news[:limit]
    except Exception as e:
        logger.error(f"Error fetching news for {symbol}: {e}")
        return []


def get_ticker_calendar(symbol: str) -> dict[str, Any]:
    """
    Fetches upcoming events (earnings, dividends) for a ticker.
    """
    try:
        ticker = yf.Ticker(symbol)
        return ticker.calendar
    except Exception as e:
        logger.error(f"Error fetching calendar for {symbol}: {e}")
        return {}


def get_ticker_dividends(symbol: str, limit: int = 5) -> pd.Series:
    """
    Fetches historical dividends for a ticker.
    """
    try:
        ticker = yf.Ticker(symbol)
        return ticker.dividends.tail(limit)
    except Exception as e:
        logger.error(f"Error fetching dividends for {symbol}: {e}")
        return pd.Series()


def get_ticker_sentiment(symbol: str) -> pd.Series | None:
    """
    Fetches analyst recommendations (sentiment).
    """
    try:
        ticker = yf.Ticker(symbol)
        recs = ticker.recommendations
        if recs is not None and not recs.empty:
            return recs.iloc[-1]
        return None
    except Exception as e:
        logger.error(f"Error fetching sentiment for {symbol}: {e}")
        return None


# yfinance>=1.x removed the Screener class in favor of a top-level yf.screen()
# function, and renamed the predefined query names (see yf.PREDEFINED_SCREENER_QUERIES).
# Map the names this API has always accepted to the new ones so callers don't break.
_SCREENER_QUERY_ALIASES = {
    "gainers": "day_gainers",
    "losers": "day_losers",
    "most_actives": "most_actives",
}


def get_top_movers(screener_type: str = "gainers", limit: int = 10) -> list[dict[str, Any]]:
    """
    Fetches top movers using yfinance's predefined screener queries.
    Supported types: 'gainers', 'losers', 'most_actives', or any name in
    yf.PREDEFINED_SCREENER_QUERIES (e.g. 'day_gainers', 'undervalued_growth_stocks').

    Raises on failure, so that an outage is not mistaken for a quiet market.
    """
    query_name = _SCREENER_QUERY_ALIASES.get(screener_type, screener_type)
    response = yf.screen(query_name, count=limit)
    if not isinstance(response, dict):
        raise RuntimeError(f"Unexpected screener response for '{query_name}'.")
    return response.get("quotes", [])[:limit]
