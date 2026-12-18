"""Market data routes: prices, news, history, intelligence and vision."""

import asyncio
import base64
import logging
import os
from datetime import datetime, timedelta
from typing import List, Optional

import pandas as pd
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.api.deps import (
    CACHE_TTL,
    INTEL_CACHE_TTL,
    historical_cache,
    intelligence_cache,
    news_store,
    price_store,
    range_delta,
)
from app.api.deps import (
    category_for,
    friendly_name,
    resolve_symbol_key,
    technical_key,
)
from app.config.config import CATEGORIES
from app.core import technical
from app.core.historical import get_historical_prices
from app.core.intelligence import get_intelligence_engine
from app.core.vision_agent import get_vision_agent

logger = logging.getLogger(__name__)

router = APIRouter(tags=["market"])

DEFAULT_INDICATORS = ["SMA 20", "Bollinger Bands", "RSI 14"]


# ── Request models ────────────────────────────────────────────────────────────
class ChatRequest(BaseModel):
    symbol: str
    query: str


class VisionRequest(BaseModel):
    symbols: List[str]
    time_range: str = "3M"
    indicators: List[str] = DEFAULT_INDICATORS


# ── Helpers ───────────────────────────────────────────────────────────────────
def _consume_chart_image(image_path: Optional[str]) -> Optional[str]:
    """Read a rendered chart as base64 and delete the temp file.

    Charts are returned inline rather than served from a static mount so the
    temp directory is never exposed, and each file is removed immediately
    after a single read to bound disk use.
    """
    if not image_path or not os.path.exists(image_path):
        return None
    try:
        with open(image_path, "rb") as image_file:
            encoded = base64.b64encode(image_file.read()).decode("utf-8")
    except OSError as e:
        logger.error(f"Failed to read chart image {image_path}: {e}")
        return None
    finally:
        try:
            os.remove(image_path)
        except OSError:
            logger.warning(f"Could not remove temp chart {image_path}")
    return encoded


# ── Routes ────────────────────────────────────────────────────────────────────
@router.get("/prices")
async def get_all_prices():
    return {
        "data": price_store.get_all(),
        "categories": CATEGORIES,
        "server_time": datetime.now().isoformat() + "Z",
    }


@router.get("/news")
async def get_news(since_timestamp: Optional[str] = None):
    return news_store.get_news_since(since_timestamp)


@router.get("/api/historical")
async def get_historical(symbol: str, range: str = "1Y"):
    actual_symbol = resolve_symbol_key(symbol)
    if not actual_symbol:
        raise HTTPException(status_code=400, detail=f"Invalid symbol: {symbol}")

    now = datetime.now()
    cache_key = (actual_symbol, range.upper())
    if cache_key in historical_cache:
        ts, cached_data = historical_cache[cache_key]
        if now - ts < CACHE_TTL:
            return {"symbol": symbol, "range": range, "data": cached_data, "cached": True}

    loop = asyncio.get_running_loop()
    try:
        data = await loop.run_in_executor(
            None, get_historical_prices, actual_symbol, now - range_delta(range), now
        )
        if data:
            historical_cache[cache_key] = (now, data)
            return {"symbol": symbol, "range": range, "data": data, "cached": False}
        raise HTTPException(status_code=404, detail="No data available.")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching historical: {e}")
        raise HTTPException(status_code=500, detail="Fetch failed.") from e


@router.post("/api/chat")
async def chat_analyst(request: ChatRequest):
    """Interactive chat with the market analyst."""
    actual_symbol = friendly_name(request.symbol)
    current_metrics = price_store.get_symbol(actual_symbol) or {}

    engine = get_intelligence_engine()
    if not engine.is_configured():
        return {
            "symbol": request.symbol,
            "response": (
                "💬 **Chat Offline**: Analyst AI is not connected. "
                f"{engine.ai_client.missing_key_message()}"
            ),
        }

    response = await engine.chat_with_analyst(
        actual_symbol, request.query, {"metrics": current_metrics}
    )
    return {"symbol": request.symbol, "response": response}


@router.get("/api/search_news")
async def search_market_news(symbol: str):
    """Web Search Agent: symbol-specific news from Finnhub and DuckDuckGo."""
    actual_symbol = friendly_name(symbol)
    engine = get_intelligence_engine()
    try:
        return await engine.search_agent(
            actual_symbol, category_for(actual_symbol), technical_key(actual_symbol)
        )
    except Exception as e:
        logger.error(f"Search agent failed for {symbol}: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.get("/api/intelligence")
async def get_intelligence(symbol: str):
    """Synthesize market intelligence for a given symbol."""
    actual_symbol = friendly_name(symbol)

    now = datetime.now()
    if actual_symbol in intelligence_cache:
        ts, cached_intel = intelligence_cache[actual_symbol]
        if now - ts < INTEL_CACHE_TTL:
            return {"symbol": symbol, "analysis": cached_intel, "cached": True}

    current_metrics = price_store.get_symbol(actual_symbol) or {}

    historical_data = []
    try:
        loop = asyncio.get_running_loop()
        historical_data = await loop.run_in_executor(
            None,
            get_historical_prices,
            technical_key(actual_symbol),
            now - timedelta(days=7),
            now,
        )
    except Exception as e:
        logger.warning(f"Could not fetch historical for intel: {e}")

    try:
        engine = get_intelligence_engine()
        if not engine.is_configured():
            return {
                "symbol": symbol,
                "analysis": (
                    "🤖 **Intelligence Terminal Offline**: "
                    f"{engine.ai_client.missing_key_message()}"
                ),
                "cached": False,
            }

        analysis = await engine.synthesize_market_view(
            actual_symbol, category_for(actual_symbol), current_metrics, historical_data
        )
        intelligence_cache[actual_symbol] = (now, analysis)
        return {"symbol": symbol, "analysis": analysis, "cached": False}
    except Exception as e:
        logger.error(f"Intelligence synthesis failed: {e}")
        return {"symbol": symbol, "analysis": f"⚠️ **Synthesis Error**: {str(e)}", "cached": False}


@router.post("/api/vision_analysis")
async def vision_analysis(request: VisionRequest):
    """Multimodal AI Analyst: render charts and pass them to the vision model."""
    engine = get_vision_agent()
    if not engine.is_configured():
        return {"error": f"Multimodal AI Analyst unavailable: {engine.ai_client.missing_key_message()}"}

    actual_symbols = [friendly_name(s) for s in request.symbols]

    try:
        results = await engine.batch_analyze(actual_symbols, request.time_range, request.indicators)

        response_data = []
        for sym, analysis, image_path in results:
            # Map back to the symbol the caller asked for, for frontend keying.
            req_sym = next((s for s in request.symbols if friendly_name(s) == sym), sym)
            response_data.append(
                {
                    "symbol": req_sym,
                    "analysis": analysis,
                    "image_base64": _consume_chart_image(image_path),
                }
            )

        return {"results": response_data}
    except Exception as e:
        logger.error(f"Vision analysis failed: {e}")
        return {"error": str(e)}


@router.get("/api/hydrate")
async def hydrate_asset(symbol: str, range: str = "1Y"):
    """Standardized asset hydration: history, technicals, intelligence, vision."""
    actual_symbol = resolve_symbol_key(symbol)
    if not actual_symbol:
        raise HTTPException(status_code=400, detail=f"Invalid symbol: {symbol}")

    friendly_symbol = friendly_name(actual_symbol)
    now = datetime.now()
    start_date = now - range_delta(range)

    try:
        # A. Data layer
        loop = asyncio.get_running_loop()
        hist_data = await loop.run_in_executor(
            None, get_historical_prices, actual_symbol, start_date, now
        )
        if not hist_data:
            raise HTTPException(status_code=404, detail="No historical data found.")

        # B. Compute layer
        df = pd.DataFrame(hist_data)
        df["date"] = pd.to_datetime(df["date"])
        df = technical.calculate_indicators(df)
        indicators = technical.get_latest_indicators(df)

        # C. Intelligence and vision layers, concurrently
        vision_agent = get_vision_agent()
        intel_engine = get_intelligence_engine()
        current_metrics = price_store.get_symbol(friendly_symbol) or {}

        intel_res, vision_results = await asyncio.gather(
            intel_engine.synthesize_market_view(
                friendly_symbol, category_for(friendly_symbol), current_metrics, hist_data[-10:]
            ),
            vision_agent.process_ticker_with_data(friendly_symbol, df, DEFAULT_INDICATORS),
        )

        _vis_sym, vis_analysis, vis_image_path = vision_results

        return {
            "symbol": friendly_symbol,
            "historical": hist_data,
            "technical": indicators,
            "intelligence": {"synthesis": intel_res},
            "vision": {
                "analysis": vis_analysis,
                "image_base64": _consume_chart_image(vis_image_path),
            },
            "timestamp": now.isoformat(),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Hydration failed for {symbol}: {e}")
        raise HTTPException(status_code=500, detail=f"Hydration pipeline failed: {str(e)}") from e
