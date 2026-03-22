# Design Spec: Hugging Face Synergy Integration
**Date:** 2026-03-17  
**Status:** Approved

## 1. Overview
Unify all developed NLP features (Sentiment, Categorization, Mood) with existing bot commands (`/news`, `/intel`, `/sentiment`, `/mood`) to work simultaneously and efficiently. This integration introduces a unified data coordinator to shared NLP results and interactive Telegram elements for expanded news views.

## 2. Architecture: Unified Data Layer
To minimize API latency and ensure consistency, we will implement a singleton provider that caches enriched results.

### 2.1 `EnrichedNewsProvider`
- **Location**: `app/core/enriched_news.py` (New)
- **Role**: Coordinates `NewsStore` and `NLPService`.
- **Logic**:
  1. Requests arrive for a symbol.
  2. Check `TTL Cache` (10-minute window).
  3. If cache miss: Fetch raw news -> Enrich top 3 via `NLPService` -> Cache results.
  4. If cache hit: Return cached results instantly.

## 3. Command Upgrades

### 3.1 `/news <symbol>` (Interactive)
- **Initial View**: Top 5 headlines (Top 3 enriched with `[Sector]` and `Sentiment Emoji`).
- **Inline Button**: `📰 Show 10 More`.
- **Callback Action**: Sends a **new message** with headlines 6-15 (unenriched for speed).

### 3.2 `/intel <symbol>` (Synergy)
- **New Section**: Prepends the "Market Intelligence" report with a `Consensus Web Sentiment` line derived from the `EnrichedNewsProvider`.

### 3.3 `/sentiment` & `/mood` (Performance)
- Both commands will now pull data exclusively from the `EnrichedNewsProvider`, ensuring that if a user runs `/news` and then `/mood`, the second command is instantaneous.

## 4. UI/UX Standards
- **Enrichment Style**: `• [{Category}] {Title} ({Emoji})`
- **Emoji Logic**: 
  - `Label == 'positive'` & `Score > 0.7` -> 🟢
  - `Label == 'negative'` & `Score > 0.7` -> 🔴
  - Otherwise -> ⚖️
- **Interactive Component**: Use `telegram.InlineKeyboardButton` and `CallbackQueryHandler`.

## 5. Performance & Constraints
- **Parallelism**: Continue using `asyncio.gather` for initial enrichment.
- **Rate Limiting**: Strictly limit background enrichment to the top 3 items to preserve HF Inference API credits.
- **Memory**: The singleton cache will be limited to the top 20 most recently requested tickers to stay within the 1GB RAM limit.
