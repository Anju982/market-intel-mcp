> **Historical document.** Written before the feature was built and not maintained since. Module paths and behaviour may have changed; see [docs/architecture.md](../../architecture.md) and the code for current state.

# Design Spec: Hugging Face Telegram Integration
**Date:** 2026-03-17  
**Status:** Approved

## 1. Overview
Expose Hugging Face (HF) serverless NLP capabilities (Sentiment Analysis, Zero-shot Categorization) directly to users via the Telegram bot. This integration follows "Approach 1: On-the-fly Enrichment" to provide real-time sentiment and sector categorization for news and market sentiment commands.

## 2. Architecture
The Telegram bot handlers will utilize the existing `NLPService` (in `app/core/nlp_service.py`) to enrich raw data fetched from Yahoo Finance or internal stores.

### 2.1 Component Interactions
- **`app/bot/telegram_bot.py`**: Updated command handlers (`/news`, `/sentiment`) and a new `/mood` handler.
- **`app/core/nlp_service.py`**: Provides `get_sentiment()` and `categorize_news()` methods.
- **`huggingface_hub`**: External API providing the inference results.

## 3. Command Specifications

### 3.1 `/news [symbol]` (Updated)
- **Logic**: Fetch news items -> Pass top 3 titles/bodies to `NLPService` -> Format output.
- **Candidate Labels**: `["Energy", "Tech", "Finance", "Commodities", "Macroeconomics"]`.
- **Output Format**:
  - `• [{Category}] {Title} ({Sentiment Emoji})`
- **Sentiment Emoji Logic**:
  - If `Label == 'positive'` AND `Score > 0.7`: 🟢
  - If `Label == 'negative'` AND `Score > 0.7`: 🔴
  - Otherwise: ⚖️

### 3.2 `/sentiment <symbol>` (Updated)
- **Logic**: Fetch analyst ratings -> Fetch top 3 news items -> Calculate news sentiment scalar -> Display summary.
- **Sentiment Mapping**: `Positive = 1.0`, `Neutral = 0.0`, `Negative = -1.0`.
- **Scalar Calculation**: `News Scalar = Average(Mapped Label Value * Score)` for the top 3 items.
- **Output Section**: 
  - `📰 News Sentiment: {Emoji} {Label} (Score: {Scalar})`

### 3.3 `/mood <symbol>` (New)
- **Logic**: Aggregate sentiment from news and technical indicators to provide a "Market Mood" verdict.
- **Aggregation Formula**: 
  - `Mood Score = (News Scalar * 0.6) + (Technical Scalar * 0.4)`
  - **Technical Scalar**: `1.0` if `Price > SMA 20`, else `-1.0`.
- **Top Signal Definition**: The news headline with the highest absolute `(Mapped Label Value * Score)`.
- **Output**: 
  - High-density summary including Mood Verdict, Primary Sector, and the "Top Signal" headline.
- **Mood Verdict Mapping**:
  - `Mood Score > 0.3`: 🚀 Bullish
  - `Mood Score < -0.3`: 📉 Bearish
  - Otherwise: ⚖️ Neutral / Mixed

## 4. Performance & Error Handling
- **Parallelism**: Use `asyncio.gather` for all HF API calls to keep latency < 3s.
- **Graceful Degradation**: If HF is unavailable or times out, display raw text without NLP enrichment.
- **Rate Limiting**: Limit enrichment to the top 3 items per command to respect HF free-tier limits and user wait times.

## 5. Future Scope
- Integration of Sinhala sentiment analysis for local market news (Phase 2).
