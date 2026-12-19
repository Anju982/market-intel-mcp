"""Shared state and symbol-resolution helpers for the API routers.

The price and news stores are process-wide singletons: the FastAPI routers,
the Telegram handlers and the MCP tools all read the same live data, so they
are constructed once here rather than per-request.
"""

import os
from datetime import timedelta

from dotenv import load_dotenv

from app.config.config import CATEGORIES, SYMBOL_MAP
from app.internal.news_store import NewsStore
from app.internal.prices_store import PricesStore

load_dotenv()

FINHUB_API_KEY = os.getenv("FinHubAPI")

# ── Process-wide stores ───────────────────────────────────────────────────────
price_store = PricesStore()
news_store = NewsStore(api_token=FINHUB_API_KEY)

# ── Response caches ───────────────────────────────────────────────────────────
# Both are read-through with a TTL check on lookup, and neither is evicted:
# the periodic cleanup task was commented out of the lifespan when the service
# moved to on-demand fetching. Keys come from user input in both cases — the
# unvalidated `range` query param for historical_cache, and any symbol string
# for intelligence_cache — so entry count is not bounded by SYMBOL_MAP.
# MAX_CACHE_ENTRIES is the cap the removed task enforced; it is currently
# unused and kept as the knob for whatever reinstates eviction.
# See docs/architecture.md.
historical_cache: dict[tuple[str, str], tuple] = {}
intelligence_cache: dict[str, tuple] = {}

CACHE_TTL = timedelta(minutes=60)
INTEL_CACHE_TTL = timedelta(hours=6)
MAX_CACHE_ENTRIES = 20

RANGE_MAP = {
    "1M": timedelta(days=30),
    "3M": timedelta(days=90),
    "6M": timedelta(days=180),
    "1Y": timedelta(days=365),
    "5Y": timedelta(days=365 * 5),
    "MAX": timedelta(days=365 * 10),
}


# ── Symbol resolution ─────────────────────────────────────────────────────────
def resolve_symbol_key(symbol: str) -> str | None:
    """Map a user-supplied symbol to its SYMBOL_MAP key (e.g. "OANDA:XAU_USD").

    Accepts either the key itself or the friendly name ("GOLD"). Returns None
    when the symbol is not tracked, which callers surface as a 400.
    """
    target = symbol.upper()
    return next(
        (k for k, v in SYMBOL_MAP.items() if v.upper() == target or k.upper() == target),
        None,
    )


def friendly_name(symbol: str) -> str:
    """Map a SYMBOL_MAP key to its friendly name ("OANDA:XAU_USD" -> "GOLD").

    Unlike resolve_symbol_key this never fails: an untracked symbol is passed
    through upper-cased, so ad-hoc tickers still reach the resolver downstream.
    """
    upper = symbol.upper()
    return SYMBOL_MAP.get(upper, upper)


def technical_key(friendly: str) -> str:
    """Reverse of friendly_name: "GOLD" -> "OANDA:XAU_USD".

    Falls back to the input so untracked tickers pass straight through to
    yfinance and Finnhub.
    """
    target = friendly.upper()
    return next((k for k, v in SYMBOL_MAP.items() if v.upper() == target), friendly)


def category_for(friendly: str) -> str:
    """Return the CATEGORIES bucket for a friendly name, or "General"."""
    target = friendly.upper()
    return next(
        (cat for cat, syms in CATEGORIES.items() if target in [s.upper() for s in syms]),
        "General",
    )


def range_delta(range_key: str) -> timedelta:
    """Look up a time range, defaulting to 1Y for unrecognised values."""
    return RANGE_MAP.get(range_key.upper(), RANGE_MAP["1Y"])
