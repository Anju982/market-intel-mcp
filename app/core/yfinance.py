import yfinance as yf
import pandas as pd
import logging
from typing import Dict, List, Any, Optional

logger = logging.getLogger(__name__)

def get_ticker_info(symbol: str) -> Dict[str, Any]:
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

def get_ticker_news(symbol: str, limit: int = 5) -> List[Dict[str, Any]]:
    """
    Fetches latest news for a ticker.
    """
    try:
        ticker = yf.Ticker(symbol)
        return ticker.news[:limit]
    except Exception as e:
        logger.error(f"Error fetching news for {symbol}: {e}")
        return []

def get_ticker_calendar(symbol: str) -> Dict[str, Any]:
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

def get_ticker_sentiment(symbol: str) -> Optional[pd.Series]:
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

def get_top_movers(screener_type: str = "gainers", limit: int = 10) -> List[Dict[str, Any]]:
    """
    Fetches top movers using yfinance Screener.
    Supported types: 'most_actives', 'gainers', 'losers', 'undervalued_growth_stocks', etc.
    """
    try:
        from yfinance import Screener
        s = Screener()
        s.set_predefined_body(screener_type)
        quotes = s.response.get("quotes", [])
        return quotes[:limit]
    except Exception as e:
        logger.error(f"Error fetching top movers ({screener_type}): {e}")
        return []
