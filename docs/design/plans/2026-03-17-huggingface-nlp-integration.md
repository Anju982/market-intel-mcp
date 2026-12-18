> **Historical document.** Written before the feature was built and not maintained since. Module paths and behaviour may have changed; see [docs/architecture.md](../../architecture.md) and the code for current state.

# Hugging Face NLP Integration Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Offload sentiment analysis and news categorization to Hugging Face's serverless Inference API to maintain a low memory footprint on GCP e2-micro.

**Architecture:** A standalone `NLPService` handles all Hugging Face API interactions using `AsyncInferenceClient`. `MarketIntelligence` is updated to utilize this service for pre-processing news data before final synthesis by Gemini.

**Tech Stack:** Python, `huggingface-hub`, `aiohttp`, `pytest-asyncio`.

---

### Task 1: Environment & Dependencies

**Files:**
- Modify: `requirements.txt`
- Modify: `.env.example`

- [ ] **Step 1: Add `huggingface-hub` to requirements**
Add `huggingface-hub>=0.20.0` to `requirements.txt`.

- [ ] **Step 2: Add `HUGGINGFACE_TOKEN` to .env.example**
Add `HUGGINGFACE_TOKEN=` to `.env.example`.

- [ ] **Step 3: Commit**
```bash
git add requirements.txt .env.example
git commit -m "chore: add huggingface-hub dependency and env var placeholder"
```

---

### Task 2: NLP Service Base Implementation

**Files:**
- Create: `app/core/nlp_service.py`
- Test: `tests/test_nlp_service.py`

- [ ] **Step 1: Write a failing test for NLPService initialization**
```python
import pytest
from app.core.nlp_service import NLPService

def test_nlp_service_init_no_token():
    with pytest.raises(ValueError, match="HUGGINGFACE_TOKEN not found"):
        NLPService(token=None)
```

- [ ] **Step 2: Run test to verify it fails**
Run: `pytest tests/test_nlp_service.py`
Expected: `ModuleNotFoundError` or `ImportError`.

- [ ] **Step 3: Implement NLPService base**
```python
import os
import logging
from typing import List, Dict, Optional
from huggingface_hub import AsyncInferenceClient

logger = logging.getLogger(__name__)

class NLPService:
    def __init__(self, token: Optional[str] = None):
        self.token = token or os.getenv("HUGGINGFACE_TOKEN")
        if not self.token:
            raise ValueError("HUGGINGFACE_TOKEN not found in environment or arguments")
        self.client = AsyncInferenceClient(token=self.token)
        
        # Model IDs
        self.finbert = "ProsusAI/finbert"
        self.sinbert = "sinhala-nlp/sinhala-sentiment-analysis-sinbert-small"
        self.zero_shot = "facebook/bart-large-mnli"
```

- [ ] **Step 4: Run test to verify it passes**
Run: `pytest tests/test_nlp_service.py`
Expected: PASS.

- [ ] **Step 5: Commit**
```bash
git add app/core/nlp_service.py tests/test_nlp_service.py
git commit -m "feat: implement NLPService base"
```

---

### Task 3: Implement Sentiment Analysis

**Files:**
- Modify: `app/core/nlp_service.py`
- Modify: `tests/test_nlp_service.py`

- [ ] **Step 1: Write a failing test for get_sentiment**
```python
@pytest.mark.asyncio
async def test_get_sentiment(mocker):
    mock_client = mocker.patch("huggingface_hub.AsyncInferenceClient.post")
    mock_client.return_value = [{"label": "positive", "score": 0.9}]
    
    service = NLPService(token="fake")
    result = await service.get_sentiment("Market is bullish")
    assert result["label"] == "positive"
```

- [ ] **Step 2: Implement get_sentiment method**
```python
    async def get_sentiment(self, text: str) -> Dict:
        try:
            response = await self.client.post(
                json={"inputs": text},
                model=self.finbert
            )
            import json
            data = json.loads(response.decode())
            # FinBERT returns a list of lists/dicts
            if isinstance(data, list) and len(data) > 0:
                if isinstance(data[0], list): return data[0][0]
                return data[0]
            return {"label": "neutral", "score": 0.0}
        except Exception as e:
            logger.error(f"HF Sentiment Error: {e}")
            return {"label": "error", "score": 0.0}
```

- [ ] **Step 3: Run tests**
Run: `pytest tests/test_nlp_service.py`
Expected: PASS.

---

### Task 4: Implement Zero-Shot Categorization

**Files:**
- Modify: `app/core/nlp_service.py`
- Modify: `tests/test_nlp_service.py`

- [ ] **Step 1: Write failing test for categorize_news**
```python
@pytest.mark.asyncio
async def test_categorize_news(mocker):
    mock_client = mocker.patch("huggingface_hub.AsyncInferenceClient.post")
    mock_client.return_value = {"labels": ["Energy", "Tech"], "scores": [0.8, 0.1]}
    
    service = NLPService(token="fake")
    category = await service.categorize_news("Oil prices surge", ["Energy", "Tech"])
    assert category == "Energy"
```

- [ ] **Step 2: Implement categorize_news**
```python
    async def categorize_news(self, text: str, candidate_labels: List[str]) -> str:
        try:
            payload = {
                "inputs": text,
                "parameters": {"candidate_labels": candidate_labels}
            }
            response = await self.client.post(
                json=payload,
                model=self.zero_shot
            )
            import json
            data = json.loads(response.decode())
            if "labels" in data and len(data["labels"]) > 0:
                return data["labels"][0]
            return "General"
        except Exception as e:
            logger.error(f"HF Categorization Error: {e}")
            return "General"
```

- [ ] **Step 3: Run tests**
Run: `pytest tests/test_nlp_service.py`
Expected: PASS.

- [ ] **Step 4: Commit**
```bash
git add app/core/nlp_service.py tests/test_nlp_service.py
git commit -m "feat: implement sentiment and categorization methods in NLPService"
```

---

### Task 5: Integrate NLPService into MarketIntelligence

**Files:**
- Modify: `app/core/intelligence.py`

- [ ] **Step 1: Update MarketIntelligence to use NLPService**
Import `NLPService` and initialize it in `__init__`.
Update `synthesize_market_view` to pre-process signals.

```python
from app.core.nlp_service import NLPService

# Inside MarketIntelligence.__init__
self.nlp = NLPService()

# Inside synthesize_market_view
# ... after getting signals ...
enriched_signals = []
for s in signals[:3]:
    sentiment = await self.nlp.get_sentiment(s['body'])
    category = await self.nlp.get_categorize_news(s['title'], ["Energy", "Tech", "Finance", "Commodities"])
    enriched_signals.append(f"- [{category}] {s['title']} (Sentiment: {sentiment['label']})")
```

- [ ] **Step 2: Verify Integration**
Run manual test script or bot locally to ensure no crashes.

- [ ] **Step 3: Commit**
```bash
git add app/core/intelligence.py
git commit -m "feat: integrate NLPService into MarketIntelligence synthesis"
```
