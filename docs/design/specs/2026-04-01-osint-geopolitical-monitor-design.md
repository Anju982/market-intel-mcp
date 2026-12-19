> **Historical document.** Written before the feature was built and not maintained since. Module paths and behaviour may have changed; see [docs/architecture.md](../../architecture.md) and the code for current state.

# Design Spec: OSINT Geopolitical & "Pizza Index" Monitor (v2 - Resource Optimized)

## 1. Overview
Integrate a real-time OSINT layer to monitor global instability via unconventional markers (e.g., "Pizza Index") and X/Twitter trends. Optimized for low-resource environments (GCP Free Tier) using a **Lazy-Fetch** architecture.

## 2. Goals & Success Criteria
- **Goal**: Provide a "Geopolitical Threat Level" assessment synthesized by Gemini.
- **Success Criteria**:
  - **On-Demand Processing**: OSINT data is fetched only when `/monitor` is called, then cached for 20 minutes.
  - **Time-Decay Scoring**: Signals lose value over 24 hours to prevent stale alerts.
  - **Sri Lanka & UAE Focus**: Regional context for port activity and keyword spikes.

## 3. Architecture & Components

### A. Data Ingestion Layer (`app/core/osint/`)
- **`twitter_monitor.py`**: Uses `twikit` to search for keyword velocity and location-based activity (e.g., "pizza", "delivery" mentions near government HQ coordinates).
- **`global_monitor.py`**: Connectors for GDELT (Global Knowledge Graph) and ACLED.
- **`monitor_manager.py`**: Handles the "Lazy Fetch" logic. If cache is >20m old, it triggers fresh scrapes; otherwise, it returns cached data.

### B. Analysis & Logic Layer
- **`app/internal/NewsStore.py`**: `OSINTBuffer` stores the last successful scrape result and timestamp.
- **`app/core/intelligence.py`**:
  - `synthesize_geopolitical_threat()`: Ingests OSINT signals into Gemini using the established `[TLDR]`, `[MACRO]`, `[VERDICT]` markers.
- **`app/core/nlp_service.py`**: Validates X rumors against GDELT news events using zero-shot classification.

### C. Presentation Layer (`app/bot/telegram_bot.py`)
- **Command `/monitor`**: Displays Threat Dial, Anomaly List, and Gemini Verdict.
- **Status Indicator**: Shows "Freshness" of data (e.g., "Data from 5 mins ago").
- **Note**: "Flash Alerts" are disabled in this version to save background CPU/Memory, replaced by "Manual Refresh" notifications.

## 4. Data Structures & Configuration

### `locations.json`
Coordinates for "Pizza Index" proximity monitoring.
- Pentagon: `[38.8719, -77.0563]`
- Kremlin: `[55.7520, 37.6175]`
- Colombo HQ: `[6.9271, 79.8612]`
- Dubai Gov Hub: `[25.2631, 55.3090]`

## 5. Scoring Algorithm (with Time-Decay)
**Formula**: `Score = BasePoints * (1 - (AgeHours / 24))`

- **X Keyword Velocity Spike** (300% increase): 40 Base Points.
- **Pizza Index Activity** (3+ deliveries mentioned near HQ): 20 Base Points.
- **ACLED Conflict Record** (within 20km of key port): 30 Base Points.

**Thresholds**:
- 🟢 **0-30 (Green)** | 🟡 **31-60 (Yellow)** | 🔴 **61-90 (Red)** | ⚫ **91+ (Black)**

## 6. Security & Dependencies
- **Keys**: `TWITTER_SESSION_COOKIES` must be present in `.env`.
- **New Dependency**: `twikit` (to be added to `requirements.txt`).
- **Safety**: Random jitter added to all `twikit` requests to simulate human behavior and prevent IP bans.
