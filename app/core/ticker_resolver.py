import asyncio
import logging
import os
import re
import threading
from collections import OrderedDict
from functools import lru_cache
from typing import Any

import yfinance as yf

from app.core.ai_provider import AIClient, get_ai_client, parse_json_response
from app.core.ticker_cache import TickerCache

logger = logging.getLogger(__name__)

# ── Manual Alias Rules (Target: ~110 keys) ──────────────────────────────────
ALIAS_RULES = {
    # Commodities
    "gold": "GOLD",
    "xau": "GOLD",
    "auusd": "GOLD",
    "spot gold": "GOLD",
    "silver": "SILVER",
    "xag": "SILVER",
    "auag": "SILVER",
    "spot silver": "SILVER",
    "platinum": "PLATINUM",
    "xpt": "PLATINUM",
    "palladium": "PALLADIUM",
    "xpd": "PALLADIUM",
    "crude": "CRUDE",
    "oil": "CRUDE",
    "wti": "CRUDE",
    "us oil": "CRUDE",
    "crude oil": "CRUDE",
    "brent": "BRENT",
    "uk oil": "BRENT",
    "brent oil": "BRENT",
    "natural gas": "NATGAS",
    "nat gas": "NATGAS",
    "natgas": "NATGAS",
    "gas": "NATGAS",
    "copper": "COPPER",
    "hg": "COPPER",
    "wheat": "WHEAT",
    "corn": "CORN",
    "soybeans": "SOYBN",
    "soy": "SOYBN",
    "sugar": "SUGAR",
    "coffee": "KC",
    "cocoa": "CC",
    "cotton": "CT",
    # Indices
    "sp500": "SPX",
    "s&p": "SPX",
    "s&p 500": "SPX",
    "spx": "SPX",
    "standard and poor": "SPX",
    "dow": "DJI",
    "dow jones": "DJI",
    "djia": "DJI",
    "industrial average": "DJI",
    "nasdaq": "NDX",
    "qqq": "NDX",
    "ndx": "NDX",
    "nasdaq 100": "NDX",
    "russell": "RUT",
    "russell 2000": "RUT",
    "vix": "VIX",
    "volatility index": "VIX",
    "fear index": "VIX",
    "dax": "DAX",
    "ger30": "DAX",
    "germany 30": "DAX",
    "ftse": "FTSE",
    "uk100": "FTSE",
    "ftse 100": "FTSE",
    "nifty": "NIFTY",
    "nifty 50": "NIFTY",
    "sensex": "SENSEX",
    "nikkei": "N225",
    "nikkei 225": "N225",
    "hang seng": "HSI",
    "hsi": "HSI",
    # Crypto
    "bitcoin": "BTC",
    "btc": "BTC",
    "bits": "BTC",
    "ethereum": "ETH",
    "eth": "ETH",
    "ether": "ETH",
    "solana": "SOL",
    "sol": "SOL",
    "ripple": "XRP",
    "xrp": "XRP",
    "cardano": "ADA",
    "ada": "ADA",
    "polkadot": "DOT",
    "dot": "DOT",
    "dogecoin": "DOGE",
    "doge": "DOGE",
    "chainlink": "LINK",
    "link": "LINK",
    "polygon": "MATIC",
    "matic": "MATIC",
    "litecoin": "LTC",
    "ltc": "LTC",
    "shiba": "SHIB",
    "shib": "SHIB",
    "shiba inu": "SHIB",
    "avalanche": "AVAX",
    "avax": "AVAX",
    "uniswap": "UNI",
    "uni": "UNI",
    "cosmos": "ATOM",
    "atom": "ATOM",
    "stellar": "XLM",
    "xlm": "XLM",
    "monero": "XMR",
    "xmr": "XMR",
    "ampleforth": "AMPL",
    "ampl": "AMPL",
    # Equities
    "apple": "AAPL",
    "macintosh": "AAPL",
    "tesla": "TSLA",
    "musk": "TSLA",
    "nvidia": "NVDA",
    "nvdia": "NVDA",
    "microsoft": "MSFT",
    "msft": "MSFT",
    "amazon": "AMZN",
    "amz": "AMZN",
    "google": "GOOGL",
    "alphabet": "GOOGL",
    "meta": "META",
    "facebook": "META",
    "netflix": "NFLX",
    "tsmc": "TSM",
    "taiwan semi": "TSM",
    "saudi aramco": "2222.SR",
    "aramco": "2222.SR",
    "berkshire": "BRK-B",
    "warren buffett": "BRK-B",
    # Colombo Stock Exchange (CSE) — full names don't resolve via yfinance's
    # search or general-purpose LLM fallback, so they need an explicit alias.
    "john keells holdings": "JKH.N0000",
    "john keells": "JKH.N0000",
    "jkh": "JKH.N0000",
    "commercial bank of ceylon": "COMB.N0000",
    "commercial bank": "COMB.N0000",
    "comb": "COMB.N0000",
    "dialog axiata": "DIAL.N0000",
    "dialog": "DIAL.N0000",
    "hatton national bank": "HNB.N0000",
    "hnb": "HNB.N0000",
    "sampath bank": "SAMP.N0000",
    "lolc holdings": "LOLC.N0000",
    "ceylon tobacco": "CTC.N0000",
    "ceylon tobacco company": "CTC.N0000",
    # Forex
    "euro": "EURUSD",
    "eur": "EURUSD",
    "pound": "GBPUSD",
    "gbp": "GBPUSD",
    "sterling": "GBPUSD",
    "yen": "USDJPY",
    "jpy": "USDJPY",
    "swissy": "USDCHF",
    "chf": "USDCHF",
    "loonie": "USDCAD",
    "cad": "USDCAD",
    "aussie": "AUDUSD",
    "aud": "AUDUSD",
    "kiwi": "NZDUSD",
    "nzd": "NZDUSD",
    "dollar index": "DXY",
    "dxy": "DXY",
    # Corporate / Brands (New)
    "whatsapp": "META",
    "instagram": "META",
    "fb": "META",
    "iphone": "AAPL",
    "tim cook": "AAPL",
    "youtube": "GOOGL",
    "waymo": "GOOGL",
    "spacex": "TSLA",
    "x.com": "TSLA",
    "twitter": "TSLA",
    # Regional Commodities (New)
    "north sea oil": "BRENT",
    "texas light": "CRUDE",
    # Forex Slang (New)
    "cable": "GBPUSD",
    "fiber": "EURUSD",
    "ninja": "USDJPY",
    # Indices (New)
    "the dow": "DJI",
    "blue chips": "DJI",
    "tech 100": "NDX",
    # Forex Slang (Extended)
    "gopher": "USDJPY",
    "chunnel": "EURGBP",
    "guppy": "GBPJPY",
    # Commodity & Indices Display Names / Shortcuts
    "ukoil": "BRENT",
    "usoil": "CRUDE",
    "xauusd": "GOLD",
    "xagusd": "SILVER",
    "xptusd": "PLATINUM",
    "xpdusd": "PALLADIUM",
    "spx500": "SPX",
    "dj30": "DJI",
    "nas100": "NDX",
    "de30": "DAX",
    # Commodity Slang (Extended)
    "black gold": "CRUDE",
    "safe haven": "GOLD",
    "safehaven": "GOLD",
    "safeheaven": "GOLD",
    "fear trade": "GOLD",
    "dr copper": "COPPER",
    "widowmaker": "NATGAS",
    "the widowmaker": "NATGAS",
    # Index Slang (Extended)
    "fear gauge": "VIX",
    "the qs": "NDX",
    "small caps": "RUT",
    # Brand Tickers (Extended)
    "budweiser": "BUD",
    "bud": "BUD",
    "harley": "HOG",
    "kfc": "YUM",
    "pizza hut": "YUM",
    "taco bell": "YUM",
    "petco": "WOOF",
}


# Alias targets whose Yahoo ticker differs from the key. Applied to aliases only,
# so typing a stock that shares a key (e.g. "CC", "CT") still gets the stock.
ALIAS_YAHOO_SYMBOLS = {
    "COPPER": "HG=F",
    "CORN": "ZC=F",
    "WHEAT": "ZW=F",
    "SOYBN": "ZS=F",
    "SUGAR": "SB=F",
    "CC": "CC=F",
    "KC": "KC=F",
    "CT": "CT=F",
    "RUT": "^RUT",
    "HSI": "^HSI",
    "N225": "^N225",
}


@lru_cache(maxsize=1)
def get_cached_aliases_display() -> str:
    """
    Generates and caches a markdown-formatted, alphabetically sorted
    list of all entries in ALIAS_RULES. Executes only once per runtime.
    """
    sorted_aliases = sorted(ALIAS_RULES.items())

    lines = ["📊 **Supported Market Aliases:**\n"]
    for alias, ticker in sorted_aliases:
        lines.append(f"• `{alias.title()}` ➔ **{ticker}**")

    return "\n".join(lines)


# ── Non-obvious mappings ───────────────────────────────────────────────────
RESOLVED_TABLE = {
    "GOLD": {"display": "XAUUSD", "yf": "GC=F", "fh": "OANDA:XAU_USD"},
    "SILVER": {"display": "XAGUSD", "yf": "SI=F", "fh": "OANDA:XAG_USD"},
    "PLATINUM": {"display": "XPTUSD", "yf": "PL=F", "fh": "OANDA:XPT_USD"},
    "PALLADIUM": {"display": "XPDUSD", "yf": "PA=F", "fh": "OANDA:XPD_USD"},
    "CRUDE": {"display": "USOIL", "yf": "CL=F", "fh": "OANDA:WTICO_USD"},
    "BRENT": {"display": "UKOIL", "yf": "BZ=F", "fh": "OANDA:BCO_USD"},
    "NATGAS": {"display": "NATGAS", "yf": "NG=F", "fh": "OANDA:NATGAS_USD"},
    "SPX": {"display": "SPX500", "yf": "^GSPC", "fh": "OANDA:SPX500_USD"},
    "DJI": {"display": "DJ30", "yf": "^DJI", "fh": "OANDA:US30_USD"},
    "NDX": {"display": "NAS100", "yf": "^IXIC", "fh": "OANDA:NAS100_USD"},
    "DAX": {"display": "DE30", "yf": "^GDAXI", "fh": "OANDA:DE30_EUR"},
    "FTSE": {"display": "UK100", "yf": "^FTSE", "fh": "OANDA:UK100_GBP"},
    "NIFTY": {"display": "NIFTY 50", "yf": "^NSEI", "fh": ""},
    "SENSEX": {"display": "SENSEX", "yf": "^BSESN", "fh": ""},
    "DXY": {"display": "DXY", "yf": "DX-Y.NYB", "fh": ""},
    "VIX": {"display": "VIX", "yf": "^VIX", "fh": ""},
}

# ── Known Crypto Symbols (~50) ──────────────────────────────────────────────
KNOWN_CRYPTO_SYMS = {
    "BTC",
    "ETH",
    "SOL",
    "XRP",
    "ADA",
    "DOT",
    "DOGE",
    "LINK",
    "MATIC",
    "LTC",
    "SHIB",
    "AVAX",
    "UNI",
    "ATOM",
    "XLM",
    "XMR",
    "AMPL",
    "ALGO",
    "NEAR",
    "BCH",
    "VET",
    "ICP",
    "FIL",
    "TRX",
    "ETC",
    "XBT",
    "LUNA",
    "FTT",
    "HBAR",
    "EGLD",
    "MANA",
    "SAND",
    "AXS",
    "THETA",
    "FTM",
    "GRT",
    "AAVE",
    "MKR",
    "CAKE",
    "STX",
    "RUNE",
    "ZEC",
    "KAVA",
    "ONE",
    "ENJ",
    "CELO",
    "LRC",
    "AR",
    "BAT",
    "ANKR",
    "PEPE",
    "WIF",
    "BONK",
    "JUP",
    "TIA",
    "SEI",
    "INJ",
    "OP",
    "ARB",
    "LDO",
}


# ISO codes that make a six-letter string a currency pair rather than a name
# ("EURUSD" is a pair, "AIRBUS" is not).
_CURRENCY_CODE_LIST = (
    "AED ARS AUD BRL CAD CHF CLP CNH CNY COP CZK DKK EGP EUR GBP HKD HUF IDR ILS INR "
    "JPY KRW KWD LKR MXN MYR NGN NOK NZD PHP PKR PLN QAR RON RUB SAR SEK SGD THB TRY "
    "TWD USD VND ZAR"
)
CURRENCY_CODES = frozenset(_CURRENCY_CODE_LIST.split())


def _is_currency_pair(symbol: str) -> bool:
    return len(symbol) == 6 and symbol[:3] in CURRENCY_CODES and symbol[3:] in CURRENCY_CODES


def _derive_tickers(symbol: str, category: str | None = None) -> dict:
    """Programmatically constructs yf/fh from a symbol."""
    upper_sym = symbol.upper()

    # 1. In RESOLVED_TABLE (highest priority)
    if upper_sym in RESOLVED_TABLE:
        return RESOLVED_TABLE[upper_sym]

    # 2. Crypto Detection
    if category == "crypto" or upper_sym in KNOWN_CRYPTO_SYMS:
        return {"display": f"{upper_sym}USD", "yf": f"{upper_sym}-USD", "fh": f"BINANCE:{upper_sym}USDT"}

    # 3. Forex Detection
    if category == "forex" or _is_currency_pair(upper_sym):
        # Basic pair derivation: EURUSD -> OANDA:EUR_USD
        if len(upper_sym) == 6:
            cur1 = upper_sym[:3]
            cur2 = upper_sym[3:]
            return {"display": upper_sym, "yf": f"{upper_sym}=X", "fh": f"OANDA:{cur1}_{cur2}"}
        # If it's just EUR but category is forex, we might want to default to USD pair
        if len(upper_sym) == 3:
            return {"display": f"{upper_sym}USD", "yf": f"{upper_sym}USD=X", "fh": f"OANDA:{upper_sym}_USD"}

    # 4. Indices (limited heuristic)
    if category == "index":
        # Check for common prefixes or known indices
        return {
            "display": upper_sym,
            "yf": f"^{upper_sym}",
            "fh": upper_sym,  # Many indices don't have free real-time on Finnhub
        }

    # 5. Default: Equity
    return {"display": upper_sym, "yf": upper_sym, "fh": upper_sym}


class TickerResolver:
    def __init__(self, gemini_api_key: str | None = None, ai_client: AIClient | None = None):
        if ai_client is not None:
            self.ai_client = ai_client
        elif gemini_api_key is not None and not os.getenv("AI_PROVIDER") and not os.getenv("OLLAMA_API_KEY"):
            self.ai_client = AIClient(provider="gemini", gemini_api_key=gemini_api_key)
        else:
            self.ai_client = get_ai_client()

        self.cache = TickerCache()

        # Thread-safe L1 memory cache (max 1000 items)
        self.l1_cache = OrderedDict()
        self.l1_lock = threading.Lock()
        self.l1_max_size = 1000

    def normalize_input(self, text: str) -> str:
        text = text.lower().strip()
        text = re.sub(r"[^\w\s\.\-&]", "", text)
        return text

    def _store_result(self, user_input: str, result: dict[str, Any]) -> None:
        """Stores result in L1 cache and offloads ChromaDB store to executor."""
        # Update L1 cache safely
        with self.l1_lock:
            self.l1_cache[user_input] = result
            self.l1_cache.move_to_end(user_input)
            if len(self.l1_cache) > self.l1_max_size:
                self.l1_cache.popitem(last=False)

        # Offload blocking ChromaDB write
        try:
            loop = asyncio.get_running_loop()
            loop.run_in_executor(None, self.cache.store, user_input, result)
        except RuntimeError:
            # If no running loop, just run synchronously (e.g. in some sync tests)
            self.cache.store(user_input, result)

    def _update_caches(self, normalized_key: str, original_input: str, result: dict[str, Any]):
        self._l1_cache[normalized_key] = result
        self._l1_cache.move_to_end(normalized_key)
        if len(self._l1_cache) > self._l1_max_size:
            self._l1_cache.popitem(last=False)

        try:

            def _log_if_error(fut):
                if not fut.cancelled() and fut.exception():
                    logger.error(f"Background cache.store failed: {fut.exception()}")

            loop = asyncio.get_running_loop()
            future = loop.run_in_executor(None, self.cache.store, original_input, result)

            # Use asyncio.ensure_future or handle wrapper if needed, but for standard Futures:
            # We can't directly add_done_callback to a concurrent.futures.Future if it's not wrapped in asyncio Future in all python versions cleanly,
            # actually run_in_executor returns an asyncio.Future wrapping the concurrent future.
            future.add_done_callback(_log_if_error)
        except Exception as e:
            logger.error(f"Failed to submit cache.store to executor: {e}")

    def _update_memory_cache(self, key: str, value: Any) -> None:
        if key in self._memory_cache:
            self._memory_cache.move_to_end(key)
        self._memory_cache[key] = value
        if len(self._memory_cache) > self._memory_cache_max_size:
            self._memory_cache.popitem(last=False)

    async def resolve(self, user_input: str) -> dict[str, Any]:
        normalized = self.normalize_input(user_input)

        # 0. Check L1 Memory Cache (Fastest)
        with self.l1_lock:
            if normalized in self.l1_cache:
                self.l1_cache.move_to_end(normalized)
                return self.l1_cache[normalized]

        loop = asyncio.get_running_loop()

        # 1. ALIAS_RULES exact match
        if normalized in ALIAS_RULES:
            key = ALIAS_RULES[normalized]
            result = self._build_response_from_key(key, "high", "alias")
            result["yf"] = ALIAS_YAHOO_SYMBOLS.get(key, result["yf"])
            self._store_result(normalized, result)
            loop.run_in_executor(None, self.cache.store, user_input, result)
            return result

        # 2. RESOLVED_TABLE exact key match
        upper_norm = normalized.upper()
        if upper_norm in RESOLVED_TABLE:
            result = self._build_response_from_key(upper_norm, "high", "exact_table")
            self._store_result(normalized, result)
            loop.run_in_executor(None, self.cache.store, user_input, result)
            return result

        # 3. Fast L1 cache check
        l1_cached = self.cache.get_l1(normalized)
        if l1_cached:
            self._store_result(normalized, l1_cached)
            return l1_cached

        # 4. Literal symbols — must run before the fuzzy vector search.
        # Exchange-qualified tickers (e.g. "COMB.N0000", "JKH.N0000"), known
        # crypto symbols and currency pairs are unambiguous; running the fuzzy
        # semantic search first lets it mismatch them against an unrelated
        # cached ticker whose embedding happens to be close (e.g. matching US
        # "COMB" instead of Colombo Stock Exchange "COMB.N0000").
        ticker_shaped = re.match(r"^[A-Z0-9.\-]{1,10}$", upper_norm)
        if ticker_shaped and (
            "." in upper_norm or "-" in upper_norm or upper_norm in KNOWN_CRYPTO_SYMS or _is_currency_pair(upper_norm)
        ):
            result = self._build_response_from_key(upper_norm, "medium", "dynamic_symbol")
            self._store_result(normalized, result)
            loop.run_in_executor(None, self.cache.store, user_input, result)
            return result

        # A single bare word may be a ticker ("AAPL") or a company name
        # ("shopify"), so ask Yahoo which it is.
        if ticker_shaped:
            typed_as_ticker = user_input.strip().isupper() and len(upper_norm) <= 5
            search_result = await self._resolve_via_search(normalized, typed_as_ticker=typed_as_ticker)
            if search_result:
                self._store_result(normalized, search_result)
                return search_result
            # Nothing found, or the search failed: take the word literally,
            # but do not cache a guess that a later search could correct.
            return self._build_response_from_key(upper_norm, "low", "dynamic_symbol")

        # 5. Vector cache search
        try:
            cached = await loop.run_in_executor(None, self.cache.search, normalized)
            if cached:
                # If found in L2, backfill L1
                self._store_result(normalized, cached)
                return cached
        except Exception as e:
            logger.warning(f"Cache search failed: {e}")

        # 6. Dynamic Search Discovery (New: Resolves brands/names without hardcoding)
        search_result = await self._resolve_via_search(normalized)
        if search_result:
            self._store_result(normalized, search_result)
            loop.run_in_executor(None, self.cache.store, user_input, search_result)
            return search_result

        # 7. LLM fallback (Ollama Cloud / Gemini)
        if self.ai_client.is_configured():
            result = await self._resolve_with_llm(user_input)
            if result.get("key"):
                self._store_result(normalized, result)
                loop.run_in_executor(None, self.cache.store, user_input, result)
                return result

        failed_response = self._build_failed_response(user_input)
        self._store_result(normalized, failed_response)
        return failed_response

    async def _resolve_via_search(self, query: str, typed_as_ticker: bool = False) -> dict[str, Any] | None:
        """
        Uses yfinance.Search to dynamically discover tickers for brand names or names.
        Sitting between static aliases and LLM fallback.

        An exact symbol match wins over Yahoo's ranking. With typed_as_ticker
        set (short, all capitals), anything but an exact match returns None so
        the input is never swapped for a different instrument.
        """
        try:
            loop = asyncio.get_running_loop()
            # yfinance.Search is a blocking network call, run in executor
            search = await loop.run_in_executor(None, lambda: yf.Search(query, max_results=8))

            quotes = [q for q in search.quotes or [] if q.get("symbol")]
            exact = next((q for q in quotes if q["symbol"].upper() == query.upper()), None)
            best = exact or (None if typed_as_ticker or not quotes else quotes[0])
            if not best:
                return None

            return self._build_response_from_quote(best)
        except Exception as e:
            logger.warning(f"Dynamic search discovery failed for '{query}': {e}")
        return None

    def _build_response_from_quote(self, quote: dict[str, Any]) -> dict[str, Any]:
        """Build a resolution from a Yahoo search hit, keeping Yahoo's own symbol."""
        symbol = quote["symbol"].upper()
        type_disp = quote.get("typeDisp", "").lower()
        key, category = symbol, None
        if "crypto" in type_disp:
            # "BTC-USD" -> "BTC"; deriving from the full symbol would double the suffix.
            if symbol.endswith("-USD"):
                key, category = symbol.removesuffix("-USD"), "crypto"
        elif "index" in type_disp:
            key, category = symbol.lstrip("^"), "index"
        elif "currency" in type_disp:
            pair = symbol.removesuffix("=X")
            if _is_currency_pair(pair):
                key, category = pair, "forex"

        result = self._build_response_from_key(key, "medium", "dynamic_search", category=category)
        result["yf"] = symbol
        return result

    def _build_response_from_key(
        self, key: str, confidence: str, matched_via: str, category: str | None = None
    ) -> dict[str, Any]:
        derived = _derive_tickers(key, category)
        return {
            "key": key,
            "display": derived["display"],
            "yf": derived["yf"],
            "fh": derived["fh"],
            "confidence": confidence,
            "matched_via": matched_via,
        }

    def _build_failed_response(self, user_input: str) -> dict[str, Any]:
        return {
            "key": None,
            "display": None,
            "yf": None,
            "fh": None,
            "confidence": "none",
            "matched_via": "failed",
            "suggestion": "Try a known symbol (e.g. BTC, AAPL, GOLD) or a full name (e.g. 'chainlink').",
        }

    async def _resolve_with_llm(self, user_input: str) -> dict[str, Any]:
        prompt = f"""
You are a financial ticker resolver. Your job is to identify the asset from natural language.
User query: "{user_input}"

Rules:
1. Identify the canonical symbol (e.g. "LINK", "AMPL", "TSM").
2. Determine category (crypto, equity, commodity, forex, index).
3. Return ONLY JSON: {{"symbol": "SYM", "category": "CAT", "confidence": "high/medium/low"}}
4. If unknown, return {{"symbol": null, "confidence": "none"}}.

Symbol Examples:
- "Chainlink" -> "LINK"
- "TSM Company" -> "TSM"
- "Gold price" -> "GOLD"
"""
        try:
            raw_text = await self.ai_client.generate_text(prompt, json_mode=True)
            data = parse_json_response(raw_text)
            symbol = data.get("symbol")
            if symbol:
                return self._build_response_from_key(
                    symbol.upper(),
                    data.get("confidence", "medium"),
                    f"{self.ai_client.provider}_llm",
                    category=(data.get("category") or "").lower(),
                )
        except Exception as e:
            logger.error(f"LLM resolution error ({self.ai_client.provider}): {e}")

        return self._build_failed_response(user_input)

    async def _resolve_with_gemini(self, user_input: str) -> dict[str, Any]:
        return await self._resolve_with_llm(user_input)

    def invalidate_cache(self, key: str) -> int:
        """Remove all cache entries for a canonical key. Returns count deleted."""
        # Clear matching entries from L1 cache
        with self.l1_lock:
            keys_to_delete = [k for k, v in self.l1_cache.items() if v.get("key") == key]
            for k in keys_to_delete:
                del self.l1_cache[k]

        # Invalidate L2 cache synchronously
        with self.l1_lock:
            # Create a list of keys to delete since we can't mutate dict during iteration
            to_delete = [k for k, v in self.l1_cache.items() if v.get("key") == key]
            for k in to_delete:
                del self.l1_cache[k]

        return self.cache.invalidate(key)


# Singleton
_resolver: TickerResolver | None = None


def get_ticker_resolver() -> TickerResolver:
    global _resolver
    if _resolver is None:
        _resolver = TickerResolver(ai_client=get_ai_client())
    return _resolver
