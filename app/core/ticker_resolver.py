import os
import json
import logging
import asyncio
import re
from typing import Dict, Optional, Any
from google import genai
from app.config.config import SYMBOL_MAP, CATEGORIES
from app.core.historical import YFINANCE_TICKERS

logger = logging.getLogger(__name__)

# ── Manual Alias Rules (from features.md) ──────────────────────────────────
ALIAS_RULES = {
    "gold": "GOLD", "xau": "GOLD", "auusd": "GOLD",
    "silver": "SILVER", "xag": "SILVER",
    "crude": "CRUDE", "oil": "CRUDE", "wti": "CRUDE", "us oil": "CRUDE",
    "brent": "BRENT", "uk oil": "BRENT",
    "natural gas": "NATGAS", "nat gas": "NATGAS", "natgas": "NATGAS",
    "bitcoin": "BTC", "btc": "BTC",
    "ethereum": "ETH", "eth": "ETH", "ether": "ETH",
    "solana": "SOL", "sol": "SOL",
    "ripple": "XRP", "xrp": "XRP",
    "sp500": "SPX", "s&p": "SPX", "s&p 500": "SPX", "spx": "SPX",
    "dow": "DJI", "dow jones": "DJI", "djia": "DJI",
    "nasdaq": "NDX", "qqq": "NDX", "ndx": "NDX",
    "apple": "AAPL",
    "tesla": "TSLA",
    "nvidia": "NVDA",
    "microsoft": "MSFT",
    "amazon": "AMZN",
    "google": "GOOGL", "alphabet": "GOOGL",
    "meta": "META", "facebook": "META",
    "euro": "EURUSD", "eur": "EURUSD",
    "pound": "GBPUSD", "gbp": "GBPUSD", "sterling": "GBPUSD",
    "yen": "USDJPY", "jpy": "USDJPY",
    "dollar index": "DXY", "dxy": "DXY",
}

# ── Reverse Lookup for Display & YF Tickers ────────────────────────────────
# features.md suggests some tickers that might not be in our current SYMBOL_MAP/YFINANCE_TICKERS.
# We'll build a resolution table based on what we have in config.py and features.md.

RESOLVED_TABLE = {
    "GOLD": {"display": "XAUUSD", "yf": "GC=F", "fh": "OANDA:XAU_USD"},
    "SILVER": {"display": "XAGUSD", "yf": "SI=F", "fh": "OANDA:XAG_USD"},
    "PLATINUM": {"display": "XPTUSD", "yf": "PL=F", "fh": "OANDA:XPT_USD"},
    "PALLADIUM": {"display": "XPDUSD", "yf": "PA=F", "fh": "OANDA:XPD_USD"},
    "CRUDE": {"display": "USOIL", "yf": "CL=F", "fh": "OANDA:WTICO_USD"},
    "BRENT": {"display": "UKOIL", "yf": "BZ=F", "fh": "OANDA:BCO_USD"},
    "NATGAS": {"display": "NATGAS", "yf": "NG=F", "fh": "OANDA:NATGAS_USD"},
    "BTC": {"display": "BTCUSD", "yf": "BTC-USD", "fh": "BINANCE:BTCUSDT"},
    "ETH": {"display": "ETHUSD", "yf": "ETH-USD", "fh": "BINANCE:ETHUSDT"},
    "SOL": {"display": "SOLUSD", "yf": "SOL-USD", "fh": "BINANCE:SOLUSDT"},
    "XRP": {"display": "XRPUSD", "yf": "XRP-USD", "fh": "BINANCE:XRPUSDT"},
    "BNB": {"display": "BNBUSD", "yf": "BNB-USD", "fh": "BINANCE:BNBUSDT"},
    "SPX": {"display": "SPX500", "yf": "^GSPC", "fh": "OANDA:SPX500_USD"},
    "DJI": {"display": "DJ30", "yf": "^DJI", "fh": "OANDA:US30_USD"},
    "NDX": {"display": "NAS100", "yf": "^IXIC", "fh": "OANDA:NAS100_USD"},
    "VIX": {"display": "VIX", "yf": "^VIX", "fh": ""},
    "EURUSD": {"display": "EURUSD", "yf": "EURUSD=X", "fh": "OANDA:EUR_USD"},
    "GBPUSD": {"display": "GBPUSD", "yf": "GBPUSD=X", "fh": "OANDA:GBP_USD"},
    "USDJPY": {"display": "USDJPY", "yf": "JPY=X", "fh": "OANDA:USD_JPY"},
    "DXY": {"display": "DXY", "yf": "DX-Y.NYB", "fh": ""},
    "AAPL": {"display": "AAPL", "yf": "AAPL", "fh": "AAPL"},
    "TSLA": {"display": "TSLA", "yf": "TSLA", "fh": "TSLA"},
    "NVDA": {"display": "NVDA", "yf": "NVDA", "fh": "NVDA"},
    "MSFT": {"display": "MSFT", "yf": "MSFT", "fh": "MSFT"},
    "AMZN": {"display": "AMZN", "yf": "AMZN", "fh": "AMZN"},
    "GOOGL": {"display": "GOOGL", "yf": "GOOGL", "fh": "GOOGL"},
    "META": {"display": "META", "yf": "META", "fh": "META"},
}

# ── Resolver Class ──────────────────────────────────────────────────────────

class TickerResolver:
    def __init__(self, gemini_api_key: Optional[str] = None):
        self.api_key = gemini_api_key
        if self.api_key:
            self.client = genai.Client(api_key=self.api_key)
            self.model_id = 'gemini-2.5-flash'
        else:
            self.client = None
            logger.warning("Gemini API key not found in TickerResolver. LLM resolution disabled.")

    def normalize_input(self, text: str) -> str:
        """Normalize input: lowercase, strip punctuation, collapse whitespace."""
        text = text.lower()
        text = re.sub(r'[^\w\s]', '', text)
        text = re.sub(r'\s+', ' ', text).strip()
        return text

    async def resolve(self, user_input: str) -> Dict[str, Any]:
        """Main entry point for resolution."""
        normalized = self.normalize_input(user_input)
        
        # 1. Check exact alias rules
        if normalized in ALIAS_RULES:
            key = ALIAS_RULES[normalized]
            return self._build_response(key, "high", "alias")

        # 2. Check canonical keys in RESOLVED_TABLE (case-insensitive)
        for key in RESOLVED_TABLE:
            if normalized == key.lower():
                return self._build_response(key, "high", "exact")

        # 3. LLM Fallback
        if self.client:
            return await self._resolve_with_gemini(user_input)

        return self._build_failed_response(user_input)

    def _build_response(self, key: str, confidence: str, matched_via: str) -> Dict[str, Any]:
        data = RESOLVED_TABLE.get(key, {"display": key, "yf": key, "fh": key})
        return {
            "key": key,
            "display": data.get("display", key),
            "yf": data.get("yf", key),
            "fh": data.get("fh", key),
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
            "suggestion": "Did you mean: gold, crude, btc?"
        }

    async def _resolve_with_gemini(self, user_input: str) -> Dict[str, Any]:
        """Uses Gemini to infer the ticker based on features.md instructions."""
        prompt = f"""
You are a financial ticker resolver. Your ONLY job is to convert user-provided text into a single canonical ticker key.

## Known Symbols
{json.dumps(RESOLVED_TABLE, indent=2)}

## Rules
1. Return ONLY valid JSON in this format:
{{
  "key": "GOLD",
  "display": "XAUUSD",
  "yf": "GC=F",
  "fh": "OANDA:XAU_USD",
  "confidence": "medium",
  "matched_via": "inferred"
}}
2. If you cannot resolve, return key: null.
3. matched_via should be 'inferred' or 'fuzzy'.
4. Do not explain.

USER INPUT: "{user_input}"
"""
        try:
            response = await asyncio.to_thread(
                self.client.models.generate_content,
                model=self.model_id,
                contents=prompt,
                config=genai.types.GenerateContentConfig(
                    response_mime_type="application/json"
                )
            )
            data = json.loads(response.text)
            return data
        except Exception as e:
            logger.error(f"Gemini ticker resolution error: {e}")
            return self._build_failed_response(user_input)

# Singleton
_resolver: Optional[TickerResolver] = None

def get_ticker_resolver() -> TickerResolver:
    global _resolver
    if _resolver is None:
        api_key = os.getenv("GEMINI_API_KEY")
        _resolver = TickerResolver(api_key)
    return _resolver
