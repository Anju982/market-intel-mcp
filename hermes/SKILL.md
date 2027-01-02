---
name: market-tracker
description: Real-time prices, AI-enriched market news, technical indicators, chart vision analysis, and geopolitical OSINT threat intelligence via the Market Tracker MCP server.
---

# Market Tracker Supporter Skill for Hermes Agent

Use the `market-tracker` MCP server whenever the user asks about financial markets, commodities, indices, crypto, bonds, technical analysis, market news sentiment, or geopolitical OSINT risk signals.

## Available Tools

1. **`resolve_ticker(query)`**
   - Resolve natural-language names, brands, or aliases (e.g. `"saudi aramco"`, `"natural gas"`, `"gold"`, `"chainlink"`) into canonical Yahoo Finance (`yf`) and Finnhub (`fh`) tickers.
   - Use this first if a symbol is ambiguous.

2. **`get_market_price(query)`**
   - Fetch current price, previous close, percentage change, currency, exchange, and market cap.
   - Ideal for quick price checks and portfolio spot lookups.

3. **`get_market_news(query?, limit?)`**
   - Fetch latest market news enriched with FinBERT sentiment and sector tags (Energy, Tech, Finance, Commodities, Macroeconomics, Geopolitics).
   - Omit `query` for general global market news.

4. **`get_market_mood(query)`**
   - High-density "vibe check" combining news sentiment consensus score and technical posture (price vs SMA 20).

5. **`get_technical_analysis(query, range="3M")`**
   - Compute `SMA_20`, `SMA_50`, `EMA_20`, `RSI_14`, and Bollinger Bands (`BB_Upper`, `BB_Mid`, `BB_Lower`) along with period change percentage.

6. **`get_market_intelligence(query)`**
   - Generate a structured geopolitical and macro market intelligence synthesis combining live web search signals, NLP sentiment, and historical context.

7. **`get_osint_threat_assessment(refresh=False, include_ai_brief=True)`**
   - Inspect global OSINT signals (GDELT conflict events, ACLED fatalities, X/Twitter velocity) and the composite threat level (`GREEN`, `YELLOW`, `RED`, `BLACK`) and score (`0-100`).

8. **`generate_chart_and_vision(query, range="3M", analyze=True, indicators=None)`**
   - `range` is `1M`, `3M`, `6M` or `1Y`. `indicators` can be `SMA 20`, `SMA 50`, `EMA 20`, `Bollinger Bands` and `RSI 14`.
   - Render a candlestick technical chart PNG and optionally run multimodal Vision AI analysis for support/resistance levels and recommendation.

9. **`get_top_movers(screener_type="gainers", limit=10)`**
   - Fetch top daily `gainers`, `losers`, or `most_actives`.

10. **`compare_assets(queries, range="3M")`**
    - Compare 2 to 5 assets at once: price, daily and period change, RSI 14 and position against SMA 20. Use it instead of one call per asset.

11. **`get_ai_provider_status()`**
    - Check which backend LLM/vision provider (`ollama` or `gemini`) and models Market Tracker is currently using.

## Recommended Workflow
- **Quick price / quote:** call `get_market_price`.
- **Deep asset briefing:** call `get_market_price` + `get_technical_analysis` + `get_market_intelligence` in parallel or sequence, then summarize concisely with key numbers, RSI/SMA posture, and macro drivers.
- **Macro / geopolitical check:** call `get_osint_threat_assessment` alongside `get_market_news` (no query) to correlate world conflict signals with commodity/market moves (Gold, Brent/WTI Oil, Natural Gas, Indices).
