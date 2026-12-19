> **Historical document.** Written before the feature was built and not maintained since. Module paths and behaviour may have changed; see [docs/architecture.md](../../architecture.md) and the code for current state.

# Design Spec: Hugging Face Serverless NLP Integration
**Date:** 2026-03-17  
**Status:** Approved

## 1. Overview
Integrate Hugging Face's serverless Inference API to provide high-fidelity NLP capabilities (Sentiment Analysis, News Categorization) to the Market Tracker without exceeding the 1GB RAM limit of the GCP `e2-micro` host.

## 2. Architecture
A standalone service `app/core/nlp_service.py` will encapsulate all interactions with Hugging Face. The `MarketIntelligence` engine will utilize this service to pre-process news before synthesizing a market verdict via Gemini.

### 2.1 Components
- **`NLPService`**: An asynchronous client using `huggingface_hub.AsyncInferenceClient`.
- **`MarketIntelligence`**: Updated to integrate NLP scores into the analyst prompt.
- **`.env`**: New variable `HUGGINGFACE_TOKEN`.

## 3. Data Flow
1. **News Acquisition**: `MarketIntelligence` fetches news from Finnhub/DuckDuckGo.
2. **Preprocessing**: 
   - `NLPService.categorize_news()`: Zero-shot classification into sectors (Energy, Tech, etc.).
   - `NLPService.get_sentiment()`: Financial sentiment scoring via `ProsusAI/finbert`.
   - `NLPService.get_sinhala_sentiment()`: Localized sentiment via `sinbert-small`.
3. **Synthesis**: Raw scores and categories are passed to Gemini 2.0 Flash to generate the final human-readable report.

## 4. Models
| Task | Model |
| :--- | :--- |
| Financial Sentiment | `ProsusAI/finbert` |
| Sinhala Sentiment | `sinhala-nlp/sinhala-sentiment-analysis-sinbert-small` |
| Categorization | `facebook/bart-large-mnli` |

## 5. Error Handling & Optimization
- **Async Implementation**: All HF calls are non-blocking.
- **Cold Start Resilience**: Implement retry logic for `503 Service Unavailable` (model loading).
- **Graceful Degradation**: If HF is unavailable, the system falls back to raw Gemini analysis.
