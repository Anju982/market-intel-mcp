> **Historical document.** Written before the feature was built and not maintained since. Module paths and behaviour may have changed; see [docs/architecture.md](../../architecture.md) and the code for current state.

# OSINT Geopolitical Monitor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a real-time OSINT layer to monitor global instability via unconventional markers (Pizza Index) and X/Twitter trends.

**Architecture:** Lazy-fetch with a 20-minute cache to minimize background resource usage on GCP Free Tier. Data is aggregated on-demand when the `/monitor` command is called.

**Tech Stack:** Python, Twikit (X/Twitter scraping), GDELT/ACLED APIs, Gemini (for synthesis), Telegram Bot API.

---

### Task 1: Environment & Dependencies
- Modify: `requirements.txt`
- Modify: `.env.example`

- [x] **Step 1: Add dependencies to requirements.txt**
```text
twikit==2.2.0
```
- [x] **Step 2: Add environment variables to .env.example**
```text
TWITTER_SESSION_COOKIES=""
ACLED_API_KEY=""
```
- [x] **Step 3: Commit changes**
```bash
git add requirements.txt .env.example
git commit -m "chore: add OSINT dependencies and env placeholders"
```

---

### Task 2: Static Configuration (Locations & Keywords)
- Create: `app/core/osint/locations.json`
- Create: `app/core/osint/keywords.json`

- [x] **Step 1: Create locations.json**
```json
{
  "government_hubs": [
    {"name": "Pentagon", "coords": [38.8719, -77.0563]},
    {"name": "Kremlin", "coords": [55.7520, 37.6175]},
    {"name": "Colombo HQ", "coords": [6.9271, 79.8612]},
    {"name": "Dubai Gov Hub", "coords": [25.2631, 55.3090]}
  ]
}
```
- [x] **Step 2: Create keywords.json**
```json
{
  "high_alert": ["blackout", "airspace", "mobilization", "border", "missile", "evacuation"]
}
```
- [x] **Step 3: Commit changes**
```bash
git add app/core/osint/locations.json app/core/osint/keywords.json
git commit -m "feat: add OSINT location and keyword configuration"
```

---

### Task 3: Internal Storage (OSINTBuffer)
- Modify: `app/internal/NewsStore.py`
- Test: `tests/test_news_store_osint.py`

- [x] **Step 1: Write failing test for OSINTBuffer**
```python
import pytest
from app.internal.NewsStore import NewsStore

def test_osint_buffer_caching():
    store = NewsStore(api_token="test")
    store.update_osint_buffer({"signals": ["test"]}, threat_level="Green")
    data = store.get_osint_data()
    assert data["threat_level"] == "Green"
    assert "last_updated" in data
```
- [x] **Step 2: Implement OSINTBuffer in NewsStore.py**
```python
class NewsStore:
    def __init__(self, api_token: str):
        # ... existing ...
        self.osint_buffer = {"signals": [], "threat_level": "Green", "last_updated": None}

    def update_osint_buffer(self, signals, threat_level):
        self.osint_buffer = {
            "signals": signals,
            "threat_level": threat_level,
            "last_updated": datetime.now(timezone.utc)
        }

    def get_osint_data(self):
        return self.osint_buffer
```
- [x] **Step 3: Run test and commit**
```bash
pytest tests/test_news_store_osint.py
git add app/internal/NewsStore.py tests/test_news_store_osint.py
git commit -m "feat: add OSINTBuffer to NewsStore"
```

---

### Task 4: Twitter Monitor with Twikit
- Create: `app/core/osint/twitter_monitor.py`
- Test: `tests/test_twitter_monitor.py`

- [x] **Step 1: Write test for keyword velocity and location search**
- [x] **Step 2: Implement TwitterMonitor with session cookies and jitter**
```python
import random
import asyncio
from twikit import Client

class TwitterMonitor:
    async def search_with_jitter(self, query):
        await asyncio.sleep(random.uniform(1, 3))
        # twikit search logic here...
```
- [x] **Step 3: Commit**
```bash
git add app/core/osint/twitter_monitor.py
git commit -m "feat: implement Twitter monitor with jitter"
```

---

### Task 5: Global Monitor & Scoring Logic
- Create: `app/core/osint/global_monitor.py`
- Create: `app/core/osint/monitor_manager.py`
- Test: `tests/test_osint_scoring.py`

- [x] **Step 1: Write test for time-decay scoring**
```python
def test_scoring_decay():
    # Verify score is lower after 12 hours
```
- [x] **Step 2: Implement monitor_manager.py with Lazy-Fetch logic**
- [x] **Step 3: Implement global_monitor.py for GDELT/ACLED**
- [x] **Step 4: Commit**
```bash
git add app/core/osint/global_monitor.py app/core/osint/monitor_manager.py
git commit -m "feat: implement monitor manager and global connectors"
```

---

### Task 6: NLP Validation & Intelligence Integration
- Modify: `app/core/nlp_service.py`
- Modify: `app/core/intelligence.py`

- [x] **Step 1: Add rumor validation to nlp_service.py**
- [x] **Step 2: Update ANALYST_PROMPT and add synthesize_geopolitical_threat in intelligence.py**
- [x] **Step 3: Commit**
```bash
git add app/core/nlp_service.py app/core/intelligence.py
git commit -m "feat: add NLP rumor validation and Gemini synthesis"
```

---

### Task 7: Telegram Command /monitor
- Modify: `app/bot/telegram_bot.py`

- [x] **Step 1: Register /monitor command**
- [x] **Step 2: Implement fetch logic with 20m cache check**
- [x] **Step 3: Commit**
```bash
git add app/bot/telegram_bot.py
git commit -m "feat: register /monitor command in Telegram bot"
```
