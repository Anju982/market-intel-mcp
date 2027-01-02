# Market Tracker Bot: Advanced Feature Roadmap

This document outlines the high-priority feature integrations for the Market Tracker Telegram Bot, optimized for deployment on resource-constrained environments (GCP `e2-micro`).

## 1. News Sentiment (Ollama decision model)

To stay within the host's 1GB RAM, headlines are labelled by a remote model.

- **Sentiment and sector tags**: one request per headline to `OLLAMA_DECISION_MODEL`.
- **Localized Sinhala Sentiment**: processing vernacular news sources (not yet built).

## 2. CSE Data Intelligence

Enhancing the `TickerResolver` and `IntelligenceAgent` with specialized Sri Lankan market datasets.

- **CSE Metadata Enrichment**: Integration of the `ThunderDrag/Sri-Lanka-Stock-Symbols-and-Metadata` dataset to provide ground-truth mapping for local ticker symbols.
- **Sector-Specific Benchmarking**: Automated comparison of ticker performance against its respective CSE industry sector average.
- **Macro-Filter**: A logic gate in `intelligence.py` that prioritizes news containing keywords like "CBSL," "Interest Rates," or "Taxation" before triggering expensive visual analysis.

## 3. Technical Optimization & Performance

Architectural improvements to maintain responsiveness under low-memory conditions.

| Feature                  | Implementation           | Benefit                                                               |
| :----------------------- | :----------------------- | :-------------------------------------------------------------------- |
| **Async Inference**      | `httpx.AsyncClient`      | Prevents blocking the main bot loop during API calls.                 |
| **Response Caching**     | Redis or Local TTL Cache | Reduces redundant calls to the AI provider APIs.                      |
| **Lazy Loading**         | Context-specific imports | Keeps the initial memory footprint below 300MB.                       |
| **Websocket Pipelining** | `app/core/WebSocket.py`  | Efficient handling of real-time price feeds via non-blocking streams. |

## 4. Enhanced Visual Analysis

Extending `vision_agent.py` to provide deeper technical insights.

- **Pattern Recognition**: Triggering Gemini 2.0 Flash to identify specific chart patterns (e.g., Head & Shoulders, Support/Resistance levels) when a user requests a `/technical` report.
- **OCR for Disclosures**: Automating the extraction of key financial figures from image-based corporate announcements (PDF-to-Image-to-Text).

## 5. Implementation Priorities

1.  **Phase 1**: Label news sentiment and sector with a remote model (done).
2.  **Phase 2**: Populate `TickerResolver` with CSE-specific symbol metadata.
3.  **Phase 3**: Use the sector tags in `intelligence.py` for noise reduction.
