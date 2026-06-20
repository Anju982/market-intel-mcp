import os
import json
import logging
import asyncio
import re
import hashlib
import threading
from collections import OrderedDict
from typing import Dict, Optional, Any, Set
from google import genai
import yfinance as yf
from collections import OrderedDict
from app.core.ticker_cache import TickerCache

logger = logging.getLogger(__name__)

# ── Manual Alias Rules (Target: ~110 keys) ──────────────────────────────────
ALIAS_RULES = {
    # Commodities
    "gold": "GOLD", "xau": "GOLD", "auusd": "GOLD", "spot gold": "GOLD",
    "silver": "SILVER", "xag": "SILVER", "auag": "SILVER", "spot silver": "SILVER",
    "platinum": "PLATINUM", "xpt": "PLATINUM",
    "palladium": "PALLADIUM", "xpd": "PALLADIUM",
    "crude": "CRUDE", "oil": "CRUDE", "wti": "CRUDE", "us oil": "CRUDE", "crude oil": "CRUDE",
    "brent": "BRENT", "uk oil": "BRENT", "brent oil": "BRENT",
    "natural gas": "NATGAS", "nat gas": "NATGAS", "natgas": "NATGAS", "gas": "NATGAS",
    "copper": "COPPER", "hg": "COPPER",
    "wheat": "WHEAT", "corn": "CORN", "soybeans": "SOYBN", "soy": "SOYBN",
    "sugar": "SUGAR", "coffee": "KC", "cocoa": "CC", "cotton": "CT",
    
    # Indices
    "sp500": "SPX", "s&p": "SPX", "s&p 500": "SPX", "spx": "SPX", "standard and poor": "SPX",
    "dow": "DJI", "dow jones": "DJI", "djia": "DJI", "industrial average": "DJI",
    "nasdaq": "NDX", "qqq": "NDX", "ndx": "NDX", "nasdaq 100": "NDX",
    "russell": "RUT", "russell 2000": "RUT",
    "vix": "VIX", "volatility index": "VIX", "fear index": "VIX",
    "dax": "DAX", "ger30": "DAX", "germany 30": "DAX",
    "ftse": "FTSE", "uk100": "FTSE", "ftse 100": "FTSE",
    "nifty": "NIFTY", "nifty 50": "NIFTY",
    "sensex": "SENSEX",
    "nikkei": "N225", "nikkei 225": "N225",
    "hang seng": "HSI", "hsi": "HSI",
    
    # Crypto
    "bitcoin": "BTC", "btc": "BTC", "bits": "BTC",
    "ethereum": "ETH", "eth": "ETH", "ether": "ETH",
    "solana": "SOL", "sol": "SOL",
    "ripple": "XRP", "xrp": "XRP",
    "cardano": "ADA", "ada": "ADA",
    "polkadot": "DOT", "dot": "DOT",
    "dogecoin": "DOGE", "doge": "DOGE",
    "chainlink": "LINK", "link": "LINK",
    "polygon": "MATIC", "matic": "MATIC",
    "litecoin": "LTC", "ltc": "LTC",
    "shiba": "SHIB", "shib": "SHIB", "shiba inu": "SHIB",
    "avalanche": "AVAX", "avax": "AVAX",
    "uniswap": "UNI", "uni": "UNI",
    "cosmos": "ATOM", "atom": "ATOM",
    "stellar": "XLM", "xlm": "XLM",
    "monero": "XMR", "xmr": "XMR",
    "ampleforth": "AMPL", "ampl": "AMPL",
    
    # Equities
    "apple": "AAPL", "macintosh": "AAPL",
    "tesla": "TSLA", "musk": "TSLA",
    "nvidia": "NVDA", "nvdia": "NVDA",
    "microsoft": "MSFT", "msft": "MSFT",
    "amazon": "AMZN", "amz": "AMZN",
    "google": "GOOGL", "alphabet": "GOOGL",
    "meta": "META", "facebook": "META",
    "netflix": "NFLX",
    "tsmc": "TSM", "taiwan semi": "TSM",
    "saudi aramco": "2222.SR", "aramco": "2222.SR",
    "berkshire": "BRK-B", "warren buffett": "BRK-B",
    
    # Forex
    "euro": "EURUSD", "eur": "EURUSD",
    "pound": "GBPUSD", "gbp": "GBPUSD", "sterling": "GBPUSD",
    "yen": "USDJPY", "jpy": "USDJPY",
    "swissy": "USDCHF", "chf": "USDCHF",
    "loonie": "USDCAD", "cad": "USDCAD",
    "aussie": "AUDUSD", "aud": "AUDUSD",
    "kiwi": "NZDUSD", "nzd": "NZDUSD",
    "dollar index": "DXY", "dxy": "DXY",

    # Corporate / Brands (New)
    "whatsapp":     "META",
    "instagram":    "META",
    "fb":           "META",
    "macintosh":    "AAPL",
    "iphone":       "AAPL",
    "tim cook":     "AAPL",
    "youtube":      "GOOGL",
    "waymo":        "GOOGL",
    "spacex":       "TSLA",
    "x.com":        "TSLA",
    "twitter":      "TSLA",

    # Regional Commodities (New)
    "uk oil":           "BRENT",
    "north sea oil":    "BRENT",
    "us oil":           "CRUDE",
    "texas light":      "CRUDE",

    # Forex Slang (New)
    "cable":    "GBPUSD",
    "fiber":    "EURUSD",
    "ninja":    "USDJPY",

    # Indices (New)
    "the dow":      "DJI",
    "blue chips":   "DJI",
    "tech 100":     "NDX",

    # Forex Slang (Extended)
    "cable":    "GBPUSD",
    "fiber":    "EURUSD",
    "ninja":    "USDJPY",
    "gopher":   "USDJPY",
    "loonie":   "USDCAD",
    "swissy":   "USDCHF",
    "aussie":   "AUDUSD",
    "kiwi":     "NZDUSD",
    "chunnel":  "EURGBP",
    "guppy":    "GBPJPY",

    # Commodity & Indices Display Names / Shortcuts
    "ukoil":            "BRENT",
    "usoil":            "CRUDE",
    "xauusd":           "GOLD",
    "xagusd":           "SILVER",
    "xptusd":           "PLATINUM",
    "xpdusd":           "PALLADIUM",
    "spx500":           "SPX",
    "dj30":             "DJI",
    "nas100":           "NDX",
    "de30":             "DAX",
    "uk100":            "FTSE",

    # Commodity Slang (Extended)
    "black gold":       "CRUDE",
    "texas light":      "CRUDE",
    "safe haven":       "GOLD",
    "safehaven":        "GOLD",
    "safeheaven":       "GOLD",
    "fear trade":       "GOLD",
    "dr copper":        "COPPER",
    "widowmaker":       "NATGAS",
    "the widowmaker":   "NATGAS",

    # Index Slang (Extended)
    "fear gauge":   "VIX",
    "fear index":    "VIX",
    "the qs":       "NDX",
    "small caps":   "RUT",

    # Brand Tickers (Extended)
    "budweiser":    "BUD",
    "bud":          "BUD",
    "harley":       "HOG",
    "kfc":          "YUM",
    "pizza hut":    "YUM",
    "taco bell":    "YUM",
    "petco":        "WOOF",
}

from functools import lru_cache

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
    "BTC", "ETH", "SOL", "XRP", "ADA", "DOT", "DOGE", "LINK", "MATIC", "LTC",
    "SHIB", "AVAX", "UNI", "ATOM", "XLM", "XMR", "AMPL", "ALGO", "NEAR", "BCH",
    "VET", "ICP", "FIL", "TRX", "ETC", "XBT", "LUNA", "FTT", "HBAR", "EGLD",
    "MANA", "SAND", "AXS", "THETA", "FTM", "GRT", "AAVE", "MKR", "CAKE", "STX",
    "RUNE", "ZEC", "KAVA", "ONE", "ENJ", "CELO", "LRC", "AR", "BAT", "ANKR",
    "PEPE", "WIF", "BONK", "JUP", "TIA", "SEI", "INJ", "OP", "ARB", "LDO"
}

def _derive_tickers(symbol: str, category: Optional[str] = None) -> dict:
    """Programmatically constructs yf/fh from a symbol."""
    upper_sym = symbol.upper()
    
    # 1. In RESOLVED_TABLE (highest priority)
    if upper_sym in RESOLVED_TABLE:
        return RESOLVED_TABLE[upper_sym]
        
    # 2. Crypto Detection
    if category == "crypto" or upper_sym in KNOWN_CRYPTO_SYMS:
        return {
            "display": f"{upper_sym}USD",
            "yf": f"{upper_sym}-USD",
            "fh": f"BINANCE:{upper_sym}USDT"
        }
        
    # 3. Forex Detection
    if category == "forex" or (len(upper_sym) == 6 and upper_sym.isalpha()):
        # Basic pair derivation: EURUSD -> OANDA:EUR_USD
        if len(upper_sym) == 6:
            cur1 = upper_sym[:3]
            cur2 = upper_sym[3:]
            return {
                "display": upper_sym,
                "yf": f"{upper_sym}=X",
                "fh": f"OANDA:{cur1}_{cur2}"
            }
        # If it's just EUR but category is forex, we might want to default to USD pair
        if len(upper_sym) == 3:
            return {
                "display": f"{upper_sym}USD",
                "yf": f"{upper_sym}USD=X",
                "fh": f"OANDA:{upper_sym}_USD"
            }
            
    # 4. Indices (limited heuristic)
    if category == "index":
        # Check for common prefixes or known indices
        return {
            "display": upper_sym,
            "yf": f"^{upper_sym}",
            "fh": upper_sym # Many indices don't have free real-time on Finnhub
        }
        
    # 5. Default: Equity
    return {
        "display": upper_sym,
        "yf": upper_sym,
        "fh": upper_sym
    }

class TickerResolver:
    def __init__(self, gemini_api_key: Optional[str] = None):
        self.api_key = gemini_api_key
        if self.api_key:
            self.client = genai.Client(api_key=self.api_key)
            self.model_id = 'gemini-2.5-flash'
        else:
            self.client = None
            logger.warning("Gemini API key not found. LLM resolution disabled.")
            
        self.cache = TickerCache()
        self.l1_cache = OrderedDict()
        self.l1_lock = threading.Lock()
        self.l1_max_size = 1000
        self._l1_cache = OrderedDict()
        self._l1_max_size = 1000
        from collections import OrderedDict
        self._memory_cache = OrderedDict()
        self._memory_cache_max_size = 1000

        # Thread-safe L1 memory cache (max 1000 items)
        self.l1_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self.l1_lock = threading.Lock()
        self.l1_max_size = 1000

    def normalize_input(self, text: str) -> str:
        text = text.lower().strip()
        text = re.sub(r'[^\w\s\.\-&]', '', text)
        return text

    def _store_result(self, user_input: str, result: Dict[str, Any]) -> None:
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
    def _update_caches(self, normalized_key: str, original_input: str, result: Dict[str, Any]):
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

    async def resolve(self, user_input: str) -> Dict[str, Any]:
        # 0. Check L1 Memory Cache (Fastest)
        with self.l1_lock:
            if user_input in self.l1_cache:
                # Move to end to maintain LRU property
                self.l1_cache.move_to_end(user_input)
                return self.l1_cache[user_input]

        normalized = self.normalize_input(user_input)
        loop = asyncio.get_running_loop()
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        
        # 0. Check L1 cache
        with self.l1_lock:
            if normalized in self.l1_cache:
                # Move to end to mark as recently used
                self.l1_cache.move_to_end(normalized)
                return self.l1_cache[normalized]

        loop = asyncio.get_running_loop()

        def store_result(result):
            # Store in L1 Cache
            with self.l1_lock:
                self.l1_cache[normalized] = result
                if len(self.l1_cache) > self.l1_max_size:
                    self.l1_cache.popitem(last=False)
            # Store in Vector Cache asynchronously
            loop.run_in_executor(None, self.cache.store, user_input, result)
        loop = asyncio.get_running_loop()
        if normalized in self._l1_cache:
            self._l1_cache.move_to_end(normalized)
            return self._l1_cache[normalized]

        if normalized in self._memory_cache:
            self._memory_cache.move_to_end(normalized)
            return self._memory_cache[normalized]

        # 1. ALIAS_RULES exact match
        if normalized in ALIAS_RULES:
            key = ALIAS_RULES[normalized]
            result = self._build_response_from_key(key, "high", "alias")
            loop.run_in_executor(None, self.cache.store, user_input, result)
            self._store_result(user_input, result)
            store_result(result)
            await loop.run_in_executor(None, self.cache.store, user_input, result)
            asyncio.create_task(asyncio.to_thread(self.cache.store, user_input, result))
            await loop.run_in_executor(None, self.cache.store, user_input, result)
            loop = asyncio.get_running_loop()
            loop.run_in_executor(None, self.cache.store, user_input, result)
            await loop.run_in_executor(None, self.cache.store, user_input, result)
            loop.run_in_executor(None, self.cache.store, user_input, result) if loop else self.cache.store(user_input, result)
            self._update_caches(normalized, user_input, result)
            self.cache.store(user_input, result)
            self._update_memory_cache(normalized, result)
            return result
            
        # 2. RESOLVED_TABLE exact key match
        upper_norm = normalized.upper()
        if upper_norm in RESOLVED_TABLE:
            result = self._build_response_from_key(upper_norm, "high", "exact_table")
            loop.run_in_executor(None, self.cache.store, user_input, result)
            self._store_result(user_input, result)
            store_result(result)
            await loop.run_in_executor(None, self.cache.store, user_input, result)
            asyncio.create_task(asyncio.to_thread(self.cache.store, user_input, result))
            await loop.run_in_executor(None, self.cache.store, user_input, result)
            loop = asyncio.get_running_loop()
            loop.run_in_executor(None, self.cache.store, user_input, result)
            await loop.run_in_executor(None, self.cache.store, user_input, result)
            loop.run_in_executor(None, self.cache.store, user_input, result) if loop else self.cache.store(user_input, result)
            self._update_caches(normalized, user_input, result)
            self.cache.store(user_input, result)
            self._update_memory_cache(normalized, result)
            return result
            
        # 3. Fast L1 cache check
        l1_cached = self.cache.get_l1(normalized)
        if l1_cached:
            return l1_cached

        # 4. Vector cache search
        try:
            cached = await loop.run_in_executor(None, self.cache.search, normalized)
            cached = await loop.run_in_executor(None, self.cache.search, normalized) if loop else self.cache.search(normalized)
            if cached:
                # If found in L2, backfill L1
                self._store_result(user_input, cached)
                with self.l1_lock:
                    self.l1_cache[normalized] = cached
                    if len(self.l1_cache) > self.l1_max_size:
                        self.l1_cache.popitem(last=False)
                self._l1_cache[normalized] = cached
                self._l1_cache.move_to_end(normalized)
                if len(self._l1_cache) > self._l1_max_size:
                    self._l1_cache.popitem(last=False)
                self._update_memory_cache(normalized, cached)
                return cached
        except Exception as e:
            logger.warning(f"Cache search failed: {e}")
            
        # 4. Dynamic symbol shortcut
        if re.match(r'^[A-Z0-9.\-]{1,10}$', upper_norm):
            result = self._build_response_from_key(upper_norm, "medium", "dynamic_symbol")
            loop.run_in_executor(None, self.cache.store, user_input, result)
            self._store_result(user_input, result)
            store_result(result)
            await loop.run_in_executor(None, self.cache.store, user_input, result)
            asyncio.create_task(asyncio.to_thread(self.cache.store, user_input, result))
            await loop.run_in_executor(None, self.cache.store, user_input, result)
            loop = asyncio.get_running_loop()
            loop.run_in_executor(None, self.cache.store, user_input, result)
            await loop.run_in_executor(None, self.cache.store, user_input, result)
            loop.run_in_executor(None, self.cache.store, user_input, result) if loop else self.cache.store(user_input, result)
            self._update_caches(normalized, user_input, result)
            self.cache.store(user_input, result)
            self._update_memory_cache(normalized, result)
            return result
            
        # 5. Dynamic Search Discovery (New: Resolves brands/names without hardcoding)
        search_result = await self._resolve_via_search(normalized)
        if search_result:
            loop.run_in_executor(None, self.cache.store, user_input, search_result)
            self._store_result(user_input, search_result)
            store_result(search_result)
            await loop.run_in_executor(None, self.cache.store, user_input, search_result)
            asyncio.create_task(asyncio.to_thread(self.cache.store, user_input, search_result))
            await loop.run_in_executor(None, self.cache.store, user_input, search_result)
            loop = asyncio.get_running_loop()
            loop.run_in_executor(None, self.cache.store, user_input, search_result)
            await loop.run_in_executor(None, self.cache.store, user_input, search_result)
            loop.run_in_executor(None, self.cache.store, user_input, search_result) if loop else self.cache.store(user_input, search_result)
            self._update_caches(normalized, user_input, search_result)
            self.cache.store(user_input, search_result)
            self._update_memory_cache(normalized, search_result)
            return search_result

        # 6. Gemini LLM fallback
        if self.client:
            result = await self._resolve_with_gemini(user_input)
            if result.get("key"):
                loop.run_in_executor(None, self.cache.store, user_input, result)
                self._store_result(user_input, result)
                store_result(result)
                await loop.run_in_executor(None, self.cache.store, user_input, result)
                asyncio.create_task(asyncio.to_thread(self.cache.store, user_input, result))
                await loop.run_in_executor(None, self.cache.store, user_input, result)
                loop = asyncio.get_running_loop()
                loop.run_in_executor(None, self.cache.store, user_input, result)
                await loop.run_in_executor(None, self.cache.store, user_input, result)
                loop.run_in_executor(None, self.cache.store, user_input, result) if loop else self.cache.store(user_input, result)
                self._update_caches(normalized, user_input, result)
                self.cache.store(user_input, result)
                self._update_memory_cache(normalized, result)
                return result

        failed_response = self._build_failed_response(user_input)
        self._update_memory_cache(normalized, failed_response)
        return failed_response

    async def _resolve_via_search(self, query: str) -> Optional[Dict[str, Any]]:
        """
        Uses yfinance.Search to dynamically discover tickers for brand names or names.
        Sitting between static aliases and LLM fallback.
        """
        try:
            loop = asyncio.get_running_loop()
            # yfinance.Search is a blocking network call, run in executor
            search = await loop.run_in_executor(None, lambda: yf.Search(query, max_results=3))
            
            if search.quotes:
                # We pick the first result but attempt to categorize it
                best = search.quotes[0]
                symbol = best.get("symbol")
                if not symbol: return None
                
                type_disp = best.get("typeDisp", "").lower()
                category = None
                if "crypto" in type_disp: category = "crypto"
                elif "index" in type_disp: category = "index"
                elif "currency" in type_disp: category = "forex"
                
                return self._build_response_from_key(
                    symbol.upper(), 
                    "medium", 
                    "dynamic_search", 
                    category=category
                )
        except Exception as e:
            logger.warning(f"Dynamic search discovery failed for '{query}': {e}")
        return None

    def _build_response_from_key(self, key: str, confidence: str, matched_via: str, category: Optional[str] = None) -> Dict[str, Any]:
        derived = _derive_tickers(key, category)
        return {
            "key": key,
            "display": derived["display"],
            "yf": derived["yf"],
            "fh": derived["fh"],
            "confidence": confidence,
            "matched_via": matched_via
        }

    def _build_failed_response(self, user_input: str) -> Dict[str, Any]:
        return {
            "key": None,
            "display": None,
            "yf": None,
            "fh": None,
            "confidence": "none",
            "matched_via": "failed",
            "suggestion": "Try a known symbol (e.g. BTC, AAPL, GOLD) or a full name (e.g. 'chainlink')."
        }

    async def _resolve_with_gemini(self, user_input: str) -> Dict[str, Any]:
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
            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(
                None, 
                lambda: self.client.models.generate_content(
                    model=self.model_id,
                    contents=prompt,
                    config=genai.types.GenerateContentConfig(response_mime_type="application/json")
                )
            )
            data = json.loads(response.text)
            symbol = data.get("symbol")
            if symbol:
                return self._build_response_from_key(
                    symbol.upper(), 
                    data.get("confidence", "medium"), 
                    "gemini_llm",
                    category=data.get("category", "").lower()
                )
        except Exception as e:
            logger.error(f"Gemini resolution error: {e}")
            
        return self._build_failed_response(user_input)

    def invalidate_cache(self, key: str) -> int:
        """Remove all cache entries for a canonical key. Returns count deleted."""
        # Clear matching entries from L1 cache
        with self.l1_lock:
            keys_to_delete = [
                k for k, v in self.l1_cache.items()
                if v.get("key") == key
            ]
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
_resolver: Optional[TickerResolver] = None

def get_ticker_resolver() -> TickerResolver:
    global _resolver
    if _resolver is None:
        api_key = os.getenv("GEMINI_API_KEY")
        _resolver = TickerResolver(api_key)
    return _resolver
