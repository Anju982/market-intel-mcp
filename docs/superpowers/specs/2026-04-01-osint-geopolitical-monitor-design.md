# Design Spec: OSINT Geopolitical & "Pizza Index" Monitor

## 1. Overview
Integrate a real-time OSINT layer to monitor global instability via unconventional markers (e.g., "Pizza Index") and X/Twitter trends. The system provides situational awareness and early warnings for market-moving geopolitical events.

## 2. Goals & Success Criteria
- **Goal**: Provide a "Geopolitical Threat Level" assessment synthesized by Gemini.
- **Success Criteria**:
  - Proactive background monitoring of X/Twitter keyword velocity.
  - "Pizza Index" tracking via specific coordinates at government hubs.
  - Integration of GDELT and ACLED for verified conflict data.
  - `/monitor` command in Telegram with instant response (< 2s).
  - Automated "FLASH ALERTS" for rapid threat level escalation.

## 3. Architecture & Components

### A. Data Ingestion Layer (`app/core/osint/`)
- **`twitter_monitor.py`**: Uses `twikit` to scrape X/Twitter for high-alert keyword velocity and localized activity spikes.
- **`global_monitor.py`**: Connectors for GDELT (Global Knowledge Graph) and ACLED (Conflict Data).
- **`monitor_manager.py`**: Orchestrates background tasks, calculates "Threat Points," and updates the central buffer.

### B. Analysis & Logic Layer
- **`app/internal/NewsStore.py`**: Extended with an `OSINTBuffer` (TTL: 24h) to store signals and the current threat level.
- **`app/core/intelligence.py`**:
  - `synthesize_geopolitical_threat()`: Gemini-powered synthesis of OSINT signals into a macro verdict.
  - Updated `ANALYST_PROMPT` to include OSINT interpretation logic.
- **`app/core/nlp_service.py`**: Uses zero-shot classification to cross-reference X rumors with verified news.

### C. Presentation Layer (`app/bot/telegram_bot.py`)
- **Commands**:
  - `/monitor`: Displays Threat Dial (emoji-based), Anomaly List, and Macro Verdict.
  - `/world`: Regional summary of geopolitical signals.
- **Flash Alerts**: Automated push notifications when the threat level escalates to Red/Black.

## 4. Data Structures & Configuration

### `locations.json`
```json
{
  "government_hubs": [
    {"name": "Pentagon", "coords": [38.8719, -77.0563]},
    {"name": "Kremlin", "coords": [55.7520, 37.6175]},
    {"name": "Colombo HQ", "coords": [6.9271, 79.8612]}
  ]
}
```

### `keywords.json`
```json
{
  "high_alert": ["blackout", "airspace", "mobilization", "border", "missile", "evacuation"]
}
```

## 5. Scoring Algorithm
- **X Keyword Spike**: +30 points
- **Pizza Index Activity**: +20 points
- **ACLED Conflict Record**: +40 points
- **GDELT Global Alert**: +10 points

**Thresholds**:
- 🟢 **0-30 (Green)**: Normal activity.
- 🟡 **31-60 (Yellow)**: Elevated chatter/activity.
- 🔴 **61-90 (Red)**: Imminent risk detected.
- ⚫ **91+ (Black)**: Crisis in progress.

## 6. Security & Privacy
- **Environment**: Sensitive keys (`TWITTER_SESSION_COOKIES`, `ACLED_API_KEY`) stored in `.env`.
- **Privacy**: No user data shared with OSINT APIs.
- **Rate Limiting**: Jittered intervals for scrapers to prevent bans.
