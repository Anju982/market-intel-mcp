import asyncio
import base64
import json
import logging
import math
import os
from datetime import datetime, timedelta
from typing import Any

import pandas as pd

from app.config.config import CATEGORIES
from app.core import technical
from app.core import yfinance as yf_core
from app.core.ai_provider import get_ai_client
from app.core.historical import get_historical_prices
from app.core.intelligence import SynthesisFailure, get_intelligence_engine
from app.core.quotes import get_quote_metrics
from app.core.ticker_resolver import get_ticker_resolver
from app.core.vision_agent import get_vision_agent
from app.mcp.validation import validate_arguments

logger = logging.getLogger(__name__)

RANGE_DELTAS = {
    "1M": timedelta(days=30),
    "3M": timedelta(days=90),
    "6M": timedelta(days=180),
    "1Y": timedelta(days=365),
    "5Y": timedelta(days=365 * 5),
}

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "resolve_ticker",
        "description": "Resolve a natural-language asset name, brand, commodity, index, or symbol (e.g. 'gold', 'saudi aramco', 'nat gas', 'btc') into canonical Yahoo Finance and Finnhub tickers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Asset name or ticker query"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_market_price",
        "description": "Get current price, previous close, percentage change, currency, exchange, and market cap for a commodity, index, crypto, bond, or equity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Asset name or ticker (e.g. 'GOLD', 'BTC', 'AAPL')"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_market_news",
        "description": "Fetch latest market news enriched with FinBERT sentiment and sector tags. Omit query for general global market news.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Optional asset name or ticker"},
                "limit": {
                    "type": "integer",
                    "description": "Max articles to return (default 10)",
                    "default": 10,
                    "minimum": 1,
                    "maximum": 50,
                },
            },
        },
    },
    {
        "name": "get_market_mood",
        "description": "Get a high-density market vibe check combining news sentiment consensus and technical posture (price vs SMA20/RSI).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Asset name or ticker"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_technical_analysis",
        "description": "Compute technical indicators (SMA 20, SMA 50, EMA 20, RSI 14, Bollinger Bands) and recent price trend for an asset.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Asset name or ticker"},
                "range": {
                    "type": "string",
                    "description": "Historical lookback window",
                    "enum": ["1M", "3M", "6M", "1Y", "5Y"],
                    "default": "3M",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_market_intelligence",
        "description": "Generate an AI-synthesized market intelligence briefing combining search signals, NLP sentiment, and historical price context.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Asset name or ticker"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_osint_threat_assessment",
        "description": "Fetch global geopolitical OSINT monitor data (GDELT conflict events, ACLED fatalities, X/Twitter velocity) with composite threat level/score and AI synthesis.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "refresh": {
                    "type": "boolean",
                    "description": "Force live OSINT refresh instead of 20-minute cache",
                    "default": False,
                },
                "include_ai_brief": {
                    "type": "boolean",
                    "description": "Include AI-synthesized geopolitical threat brief",
                    "default": True,
                },
            },
        },
    },
    {
        "name": "generate_chart_and_vision",
        "description": "Generate a candlestick technical chart PNG and optionally analyze it using the configured Vision AI model (Ollama Cloud or Gemini).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Asset name or ticker"},
                "range": {
                    "type": "string",
                    "enum": ["1M", "3M", "6M", "1Y"],
                    "default": "3M",
                },
                "analyze": {
                    "type": "boolean",
                    "description": "Run multimodal Vision AI analysis on the rendered chart",
                    "default": True,
                },
                "indicators": {
                    "type": "array",
                    "items": {"type": "string", "enum": ["SMA 20", "SMA 50", "EMA 20", "Bollinger Bands", "RSI 14"]},
                    "description": "Technical overlays to plot (default: SMA 20, Bollinger Bands, RSI 14)",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_top_movers",
        "description": "Get top daily market gainers, losers, or most active equities via Yahoo Finance screener.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "screener_type": {
                    "type": "string",
                    "enum": ["gainers", "losers", "most_actives"],
                    "default": "gainers",
                },
                "limit": {"type": "integer", "default": 10, "minimum": 1, "maximum": 50},
            },
        },
    },
    {
        "name": "compare_assets",
        "description": "Compare 2 to 5 assets side by side: price, daily and period change, RSI 14 and position against SMA 20. Prefer this over calling price and technical tools once per asset.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "queries": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 2,
                    "maxItems": 5,
                    "description": "Asset names or tickers (e.g. ['gold', 'silver', 'AAPL'])",
                },
                "range": {"type": "string", "enum": ["1M", "3M", "6M", "1Y"], "default": "3M"},
            },
            "required": ["queries"],
        },
    },
    {
        "name": "get_ai_provider_status",
        "description": "Inspect the active AI provider (ollama or gemini), active text/vision models, and configuration status.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _output(required: list[str], **properties: str | list[str] | None) -> dict[str, Any]:
    """Output schema listing each field's JSON type; None leaves a field untyped."""
    return {
        "type": "object",
        "properties": {name: {"type": kind} if kind else {} for name, kind in properties.items()},
        "required": required,
    }


_NUMBER = ["number", "null"]
_TEXT = ["string", "null"]

# name -> (title, output schema)
_TOOL_DETAILS: dict[str, tuple[str, dict[str, Any]]] = {
    "resolve_ticker": (
        "Resolve a ticker",
        _output(
            ["key", "yf"], key="string", display="string", yf="string", fh=_TEXT, confidence=None, matched_via="string"
        ),
    ),
    "get_market_price": (
        "Current price",
        _output(["resolution", "quote"], query=_TEXT, resolution="object", quote="object", warning="string"),
    ),
    "get_market_news": (
        "Market news",
        _output(
            ["symbol", "article_count", "articles"],
            symbol="string",
            consensus_score=_NUMBER,
            article_count="integer",
            articles="array",
            warning="string",
        ),
    ),
    "get_market_mood": (
        "Market mood",
        _output(
            ["symbol", "technical", "top_articles"],
            symbol="string",
            yf="string",
            consensus_score=_NUMBER,
            technical="object",
            top_articles="array",
            warning="string",
        ),
    ),
    "get_technical_analysis": (
        "Technical indicators",
        _output(
            ["symbol", "indicators"],
            symbol="string",
            yf="string",
            range="string",
            latest_price=_NUMBER,
            period_change_pct=_NUMBER,
            indicators="object",
        ),
    ),
    "get_market_intelligence": (
        "AI market briefing",
        _output(
            ["symbol", "report"],
            symbol="string",
            category="string",
            ai_provider="string",
            ai_model=_TEXT,
            quote="object",
            report="string",
            warning="string",
        ),
    ),
    "get_osint_threat_assessment": (
        "Geopolitical threat level",
        _output(
            ["threat_level", "sources", "top_signals"],
            threat_level=_TEXT,
            threat_score=_NUMBER,
            sources="object",
            signal_count="integer",
            top_signals="array",
            ai_brief=_TEXT,
            ai_brief_error=_TEXT,
            last_updated=_TEXT,
        ),
    ),
    "generate_chart_and_vision": (
        "Chart and visual analysis",
        _output(["symbol"], symbol="string", range="string", indicators="array", vision_analysis=None),
    ),
    "get_top_movers": ("Top movers", _output(["screener_type", "quotes"], screener_type="string", quotes="array")),
    "compare_assets": ("Compare assets", _output(["range", "assets"], range="string", assets="array")),
    "get_ai_provider_status": ("AI provider status", _output([])),
}

for _tool in MCP_TOOLS:
    _title, _tool["outputSchema"] = _TOOL_DETAILS[_tool["name"]]
    _tool["title"] = _title
    _tool["annotations"] = {
        "title": _title,
        "readOnlyHint": True,
        "destructiveHint": False,
        # Only the provider status is answered without calling out to the internet.
        "openWorldHint": _tool["name"] != "get_ai_provider_status",
    }

# Seconds. The slow tools stay under the 90s client timeout in hermes/config.example.yaml.
DEFAULT_TIMEOUT_SECONDS = 30.0
TOOL_TIMEOUT_SECONDS = {
    "get_market_news": 60.0,
    "get_market_mood": 60.0,
    "get_market_intelligence": 85.0,
    "get_osint_threat_assessment": 85.0,
    "generate_chart_and_vision": 85.0,
}


def _without_nan(value: Any) -> Any:
    """Replace NaN and infinity, which are not valid JSON, with null."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {key: _without_nan(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_without_nan(item) for item in value]
    return value


def _json_result(payload: Any) -> list[dict[str, Any]]:
    return [{"type": "text", "text": json.dumps(_without_nan(payload), default=str, separators=(",", ":"))}]


def _compact_quote(quote: dict[str, Any]) -> dict[str, Any]:
    """The fields of a Yahoo screener quote an agent needs, out of several dozen."""
    return {
        "symbol": quote.get("symbol"),
        "name": quote.get("shortName") or quote.get("longName"),
        "price": quote.get("regularMarketPrice"),
        "change_pct": quote.get("regularMarketChangePercent"),
        "volume": quote.get("regularMarketVolume"),
        "market_cap": quote.get("marketCap"),
        "currency": quote.get("currency"),
    }


def _compact_article(article: dict[str, Any]) -> dict[str, Any]:
    """Headline, link and source from a raw Yahoo news item."""
    content = article.get("content") or article
    return {
        "title": content.get("title"),
        "url": (content.get("canonicalUrl") or {}).get("url") or content.get("link"),
        "publisher": (content.get("provider") or {}).get("displayName") or content.get("publisher"),
        "published": content.get("pubDate"),
    }


async def _resolve_or_raise(query: str) -> dict[str, Any]:
    if not query or not query.strip():
        raise ValueError("Missing required 'query' parameter.")
    resolver = get_ticker_resolver()
    res = await resolver.resolve(query.strip())
    if not res.get("key"):
        raise ValueError(f"Could not resolve asset '{query}'.")
    return res


def _resolve_category(display_symbol: str) -> str:
    upper = display_symbol.upper()
    return next(
        (cat for cat, syms in CATEGORIES.items() if upper in [s.upper() for s in syms]),
        "General",
    )


async def _asset_snapshot(query: str, delta: timedelta) -> dict[str, Any]:
    """One row of compare_assets. A failure is reported in the row, not raised."""
    try:
        res = await _resolve_or_raise(query)
        now = datetime.now()
        loop = asyncio.get_running_loop()
        hist, quote = await asyncio.gather(
            loop.run_in_executor(None, get_historical_prices, res["yf"], now - delta, now),
            get_quote_metrics(res["yf"]),
        )
        if not hist:
            raise RuntimeError(f"No historical price data found for {res['yf']}.")

        df = technical.calculate_indicators(pd.DataFrame(hist))
        indicators = technical.get_latest_indicators(df)
        first, last = float(df["price"].iloc[0]), float(df["price"].iloc[-1])
        price = quote.get("price", last)
        sma20 = indicators.get("sma_20")
        return {
            "query": query,
            "symbol": res["display"],
            "yf": res["yf"],
            "currency": quote.get("currency"),
            "price": price,
            "day_change_pct": quote.get("change_pct"),
            "period_change_pct": round((last - first) / first * 100, 2) if first else None,
            "rsi_14": indicators.get("rsi_14"),
            "sma_20": sma20,
            "above_sma_20": None if sma20 is None else price > sma20,
        }
    except Exception as e:
        return {"query": query, "error": str(e)}


async def call_mcp_tool(
    name: str,
    arguments: dict[str, Any] | None = None,
    news_store: Any = None,
    price_store: Any = None,
) -> tuple[list[dict[str, Any]], bool]:
    """Execute a Market Tracker MCP tool and return (content_blocks, is_error)."""
    try:
        schema = next((tool["inputSchema"] for tool in MCP_TOOLS if tool["name"] == name), None)
        if schema is None:
            return [{"type": "text", "text": f"Unknown MCP tool: {name}"}], True
        args = validate_arguments(schema, arguments)
        time_limit = TOOL_TIMEOUT_SECONDS.get(name, DEFAULT_TIMEOUT_SECONDS)
        return await asyncio.wait_for(_run_tool(name, args, news_store, price_store), time_limit)

    except asyncio.TimeoutError:
        logger.error(f"MCP tool '{name}' timed out")
        return [{"type": "text", "text": f"Tool '{name}' did not finish in time. Try again shortly."}], True
    except Exception as e:
        logger.error(f"MCP tool '{name}' failed: {e}")
        return [{"type": "text", "text": f"Tool '{name}' error: {e!s}"}], True


async def _run_tool(
    name: str,
    args: dict[str, Any],
    news_store: Any,
    price_store: Any,
) -> tuple[list[dict[str, Any]], bool]:
    if name == "resolve_ticker":
        res = await _resolve_or_raise(args.get("query", ""))
        return _json_result(res), False

    if name == "get_market_price":
        res = await _resolve_or_raise(args.get("query", ""))
        yf_sym = res["yf"]
        display = res["display"]

        loop = asyncio.get_running_loop()
        info = await loop.run_in_executor(None, yf_core.get_ticker_info, yf_sym)
        stored = price_store.get_symbol(display) if price_store else None

        if (not info or info.get("last_price") is None) and stored:
            info = {"last_price": stored.get("price"), "source": "price_store"}
        elif info:
            info["source"] = "yfinance"

        payload: dict[str, Any] = {
            "query": args.get("query"),
            "resolution": res,
            "quote": info or {},
        }
        if not info or info.get("last_price") is None:
            # The symbol resolved, but neither yfinance nor the price
            # store has a quote for it — don't return an empty object
            # with no explanation (e.g. yfinance has no reliable data
            # for some exchange-qualified symbols like CSE listings).
            payload["warning"] = f"No quote data available for '{yf_sym}'."
        return _json_result(payload), False

    if name == "get_market_news":
        query = args.get("query")
        limit = int(args.get("limit", 10))
        yf_sym = None
        res = None
        if query and str(query).strip():
            res = await _resolve_or_raise(str(query))
            yf_sym = res["yf"]

        try:
            from app.core.synergy_provider import get_synergy_provider

            provider = get_synergy_provider()
            data = await provider.get_synergy_data(symbol=yf_sym, news_store=news_store)
            articles = (data.get("articles") or [])[:limit]
            return _json_result(
                {
                    "symbol": res["display"] if res else "GENERAL_MARKET",
                    "consensus_score": data.get("consensus_score"),
                    "article_count": len(articles),
                    "articles": articles,
                    **({"warning": data["warning"]} if data.get("warning") else {}),
                }
            ), False
        except ValueError as nlp_err:
            # Graceful fallback when HUGGINGFACE_TOKEN is not configured
            loop = asyncio.get_running_loop()
            target = yf_sym or "SPY"
            raw = await loop.run_in_executor(None, yf_core.get_ticker_news, target, limit)
            return _json_result(
                {
                    "symbol": res["display"] if res else "GENERAL_MARKET",
                    "warning": str(nlp_err),
                    "article_count": len(raw),
                    "articles": [_compact_article(article) for article in raw],
                }
            ), False

    if name == "get_market_mood":
        res = await _resolve_or_raise(args.get("query", ""))
        from app.core.synergy_provider import get_synergy_provider

        try:
            provider = get_synergy_provider()
            data = await provider.get_synergy_data(symbol=res["yf"], news_store=news_store)
        except ValueError as nlp_err:
            # Graceful fallback when HUGGINGFACE_TOKEN is not configured,
            # matching get_market_news above — sentiment/news enrichment
            # is unavailable, but technicals can still be reported.
            now = datetime.now()
            loop = asyncio.get_running_loop()
            hist = await loop.run_in_executor(None, get_historical_prices, res["yf"], now - timedelta(days=30), now)
            tech_data: dict[str, Any] = {}
            if hist:
                df = pd.DataFrame(hist)
                df = technical.calculate_indicators(df)
                latest = technical.get_latest_indicators(df)
                price = float(df["price"].iloc[-1]) if "price" in df.columns and not df.empty else None
                sma20 = latest.get("sma_20")
                tech_data = {
                    "price": price,
                    "sma20": sma20,
                    "bullish": price is not None and sma20 is not None and price > sma20,
                }
            data = {"articles": [], "consensus_score": None, "technical": tech_data, "warning": str(nlp_err)}
        mood_payload: dict[str, Any] = {
            "symbol": res["display"],
            "yf": res["yf"],
            "consensus_score": data.get("consensus_score"),
            "technical": data.get("technical", {}),
            "top_articles": (data.get("articles") or [])[:5],
        }
        if data.get("warning"):
            mood_payload["warning"] = data["warning"]
        return _json_result(mood_payload), False

    if name == "get_technical_analysis":
        res = await _resolve_or_raise(args.get("query", ""))
        range_key = str(args.get("range", "3M")).upper()
        delta = RANGE_DELTAS.get(range_key, RANGE_DELTAS["3M"])
        now = datetime.now()

        loop = asyncio.get_running_loop()
        hist = await loop.run_in_executor(None, get_historical_prices, res["yf"], now - delta, now)
        if not hist:
            raise RuntimeError(f"No historical price data found for {res['yf']}.")

        df = pd.DataFrame(hist)
        df["date"] = pd.to_datetime(df["date"])
        df = technical.calculate_indicators(df)
        indicators = technical.get_latest_indicators(df)

        latest_price = float(df["price"].iloc[-1])
        first_price = float(df["price"].iloc[0])
        period_change_pct = ((latest_price - first_price) / first_price) * 100 if first_price else 0.0

        return _json_result(
            {
                "symbol": res["display"],
                "yf": res["yf"],
                "range": range_key,
                "latest_price": latest_price,
                "period_change_pct": round(period_change_pct, 2),
                "indicators": indicators,
            }
        ), False

    if name == "get_market_intelligence":
        res = await _resolve_or_raise(args.get("query", ""))
        display = res["display"]
        category = _resolve_category(display)
        now = datetime.now()
        loop = asyncio.get_running_loop()
        current_metrics = await get_quote_metrics(res["yf"])
        hist = await loop.run_in_executor(None, get_historical_prices, res["yf"], now - timedelta(days=7), now)

        engine = get_intelligence_engine()
        report = await engine.synthesize_market_view(display, category, current_metrics, hist)
        if isinstance(report, SynthesisFailure):
            return [{"type": "text", "text": str(report)}], True

        intel_payload: dict[str, Any] = {
            "symbol": display,
            "category": category,
            "ai_provider": engine.ai_client.provider,
            "ai_model": engine.ai_client.active_model,
            "quote": current_metrics,
            "report": report,
        }
        if not current_metrics:
            intel_payload["warning"] = (
                f"No current quote for '{res['yf']}'; the report was written without a live price."
            )
        return _json_result(intel_payload), False

    if name == "get_osint_threat_assessment":
        from app.core.osint.monitor_manager import MonitorManager
        from app.internal.news_store import NewsStore

        store = news_store or NewsStore(api_token=os.getenv("FinHubAPI") or "")
        manager = MonitorManager(store)
        osint_data = await manager.get_latest_monitor_data(force_refresh=bool(args.get("refresh", False)))

        ai_brief = None
        ai_brief_error = None
        if args.get("include_ai_brief", True):
            engine = get_intelligence_engine()
            ai_brief = await engine.synthesize_geopolitical_threat(osint_data)
            if isinstance(ai_brief, SynthesisFailure):
                ai_brief, ai_brief_error = None, str(ai_brief)

        return _json_result(
            {
                "threat_level": osint_data.get("threat_level"),
                "threat_score": osint_data.get("threat_score"),
                "sources": osint_data.get("sources", {}),
                "signal_count": len(osint_data.get("signals", [])),
                "top_signals": sorted(
                    osint_data.get("signals", []),
                    key=lambda x: x.get("threat_points", 0),
                    reverse=True,
                )[:10],
                "ai_brief": ai_brief,
                "ai_brief_error": ai_brief_error,
                "last_updated": osint_data.get("last_updated"),
            }
        ), False

    if name == "generate_chart_and_vision":
        res = await _resolve_or_raise(args.get("query", ""))
        range_key = str(args.get("range", "3M")).upper()
        indicators = args.get("indicators") or ["SMA 20", "Bollinger Bands", "RSI 14"]
        analyze = bool(args.get("analyze", True))

        agent = get_vision_agent()
        delta = RANGE_DELTAS.get(range_key, RANGE_DELTAS["3M"])
        now = datetime.now()
        loop = asyncio.get_running_loop()
        hist = await loop.run_in_executor(None, get_historical_prices, res["yf"], now - delta, now)
        if not hist:
            raise RuntimeError(f"No historical price data found for {res['yf']}.")

        df = pd.DataFrame(hist)
        df["date"] = pd.to_datetime(df["date"])
        df = technical.calculate_indicators(df)

        image_path = await agent.generate_chart_image(res["display"], df, indicators)
        analysis = None
        image_b64 = None
        try:
            if analyze:
                intel = get_intelligence_engine()
                signals = await intel.get_search_signals(
                    f"{res['display']} market news technical analysis {now.strftime('%Y-%m-%d')}",
                    max_results=3,
                )
                signal_text = (
                    "\n".join(f"- {s.get('title', '')}: {s.get('body', '')}" for s in signals)
                    if signals
                    else "No relevant recent signals found."
                )
                analysis = await agent.analyze_chart(res["display"], image_path, signal_text)

            if image_path and os.path.exists(image_path):
                with open(image_path, "rb") as img_f:
                    image_b64 = base64.b64encode(img_f.read()).decode("utf-8")
        finally:
            if image_path and os.path.exists(image_path):
                os.remove(image_path)

        content = _json_result(
            {
                "symbol": res["display"],
                "range": range_key,
                "indicators": indicators,
                "vision_analysis": analysis,
            }
        )
        if image_b64:
            content.append({"type": "image", "data": image_b64, "mimeType": "image/png"})
        # The chart is still returned, but a requested analysis that failed is an error.
        return content, analyze and "error" in (analysis or {})

    if name == "get_top_movers":
        screener_type = str(args.get("screener_type", "gainers"))
        limit = int(args.get("limit", 10))
        loop = asyncio.get_running_loop()
        quotes = await loop.run_in_executor(None, yf_core.get_top_movers, screener_type, limit)
        return _json_result({"screener_type": screener_type, "quotes": [_compact_quote(q) for q in quotes]}), False

    if name == "compare_assets":
        range_key = args.get("range", "3M")
        assets = await asyncio.gather(*(_asset_snapshot(q, RANGE_DELTAS[range_key]) for q in args["queries"]))
        return _json_result({"range": range_key, "assets": assets}), all("error" in a for a in assets)

    if name == "get_ai_provider_status":
        return _json_result(get_ai_client().get_status()), False

    raise RuntimeError("Tool is listed but has no handler.")
