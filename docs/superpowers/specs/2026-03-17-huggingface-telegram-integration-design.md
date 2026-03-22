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
- **Output Format**:
  - `• [{Category}] {Title} ({Sentiment Emoji})`
- **Emojis**: 🟢 (Positive), 🔴 (Negative), ⚖️ (Neutral).

### 3.2 `/sentiment <symbol>` (Updated)
- **Logic**: Fetch analyst ratings -> Fetch top 3 news items -> Calculate average news sentiment score -> Display summary.
- **Output Section**: 
  - `📰 News Sentiment: {Emoji} {Label} (Score: {Score})`

### 3.3 `/mood <symbol>` (New)
- **Logic**: Aggregate sentiment from news and technical indicators (RSI/SMA) to provide a "Market Mood" verdict.
- **Output**: 
  - High-density summary including Sentiment, Sector, and the "Top Signal" headline.

## 4. Performance & Error Handling
- **Parallelism**: Use `asyncio.gather` for all HF API calls to keep latency < 3s.
- **Graceful Degradation**: If HF is unavailable or times out, display raw text without NLP enrichment.
- **Rate Limiting**: Limit enrichment to the top 3 items per command to respect HF free-tier limits and user wait times.

## 5. Future Scope
- Integration of Sinhala sentiment analysis for local market news (Phase 2).
