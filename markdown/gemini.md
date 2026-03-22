# Project Context for Gemini / LLM Assistants

This file provides system instructions and architectural context for AI coding assistants working on the **Commodity Price Tracker**. When interacting with the Gemini CLI or other AI agents, provide this file as context so they understand the project's structure, goals, and conventions.

## Project Overview

The Commodity Price Tracker is a real-time dashboard that fetches live market data via Finnhub/Yahoo Finance and displays it using a Streamlit frontend. It features a standardized Data Hydration Pipeline that automatically synchronizes historical data, technical analysis, market intelligence, and Multimodal Vision reasoning upon asset selection.

## Tech Stack

- **Backend:** Python + FastAPI
- **Frontend:** Python + Streamlit
- **Data Source:** Finnhub WebSocket API (`wss://ws.finnhub.io`)
- **Concurrency:** Threading (for the WebSocket connection) and Uvicorn for standard async HTTP handling.

## Code Architecture

1. **`main.py`:** The FastAPI application. Manages background polling, WebSockets, and the `/api/hydrate` pipe which orchestrates concurrent analysis layers (Historical, Technical, Intelligence, Vision).
2. **`app/bot/telegram_bot.py`:** Main interaction layer. Handles command routing and formats AI responses for Telegram.
3. **`app/core/ticker_resolver.py`:** A multi-step resolution pipeline:
   - Normalize user input.
   - Check `ALIAS_RULES` (e.g., "gold" -> "GOLD").
   - Check `RESOLVED_TABLE` for canonical mappings.
   - **Vector Cache Hit Check** (ChromaDB).
   - Dynamic ticker derivation (Regex-based).
   - **Dynamic Market Search Discovery** via `yfinance.Search` for brands/names.
   - **Gemini LLM Fallback** for complex natural language names.
   - **Alias Display:** Cached alphabetic list of supported aliases for the `/aliases` command.
4. **`app/core/ticker_cache.py`**: Persistent local ChromaDB storage for ticker resolutions to minimize LLM latency and API costs.
5. **`app/core/nlp_service.py`**: A dedicated NLP client using the Hugging Face serverless Inference API. Performs zero-shot categorization and financial sentiment scoring.
6. **`PricesStore.py`**: An in-memory, thread-safe data structure holding the latest price updates.
7. **`intelligence.py`**: `MarketIntelligence` engine that synthesizes market signals via news, metrics, and Gemini. Now enriched with NLP labels.
8. **`vision_agent.py`**: `VisionAgent` that generates technical charts and performs multimodal reasoning using `gemini-2.0-flash`.
9. **`historical.py`**: Data fetcher for Yahoo Finance historical candles.

## Future Development Guidelines

When adding features or fixing bugs in this project, adhere to the following rules:

1. **Ticker Resolution:** Always use `TickerResolver.resolve()` for any user-facing asset query. Do not manually map symbols.
2. **Hydration Sync:** Use the `/api/hydrate` endpoint for new UI sections to ensure data consistency across analysis layers.
3. **Model Versioning:** Use `gemini-2.0-flash` for high-throughput vision and intelligence tasks.
4. **Concurrency**: Leverage `asyncio.gather` for independent external API calls (e.g., fetching news + historical data) to maintain low latency.
5. **NLP Enrichment**: Use `NLPService` for any sentiment analysis or news categorization tasks. Limit real-time enrichment to the top 3 items to maintain performance and stay within API limits.
6. **Cache Management**: Use `scripts/cache_admin.py` to inspect or invalidate the ticker cache if mappings become stale.
6. **State Management:** The `PricesStore` must remain thread-safe. Always use locks when mutating shared states.
7. **Dependencies:** Update `requirements.txt` when adding new AI or data libraries.
