> **Historical document.** Written before the feature was built and not maintained since. Module paths and behaviour may have changed; see [docs/architecture.md](../../architecture.md) and the code for current state.

# OSINT Geopolitical Monitor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Integrate advanced OSINT features to detect geopolitical instability and provide proactive alerts via Telegram.

**Architecture:** Merges new signal acquisition logic into existing OSINT monitors, enhances the storage layer with TTL-based signals, and adds a background watchdog for real-time alerts.

**Tech Stack:** Python, Twikit (X/Twitter), ACLED API, GDELT API, Gemini API, python-telegram-bot.

---

### Task 1: Environment & Storage Scaffolding

**Files:**
- Modify: `.env.example`
- Modify: `app/internal/NewsStore.py`
- Create: `data/subscribers.json` (initialized as `[]`)

- [ ] **Step 1: Update .env.example**
Add `TWITTER_SESSION_COOKIES`, `ACLED_API_KEY`, `ACLED_EMAIL`, `GOOGLE_MAPS_API_KEY`, and `MARINE_TRAFFIC_API_KEY`.

- [ ] **Step 2: Update NewsStore.py with OSINTSignal and TTL**
Define `OSINTSignal` TypedDict. Update `update_osint_buffer` and add `purge_expired_signals()` logic. Implement subscriber tracking methods.

- [ ] **Step 3: Initialize data/subscribers.json**
Ensure the data directory and a blank subscribers list exist.

### Task 2: Signal Acquisition Upgrades

**Files:**
- Modify: `app/core/osint/keywords.json`
- Modify: `app/core/osint/twitter_monitor.py`
- Modify: `app/core/osint/global_monitor.py`

- [ ] **Step 1: Update keywords.json**
Add Tier 1/2/3 keywords and Pizza Index targets (government hubs).

- [ ] **Step 2: Enhance TwitterMonitor**
Implement `scan_all_tiers()` and `get_pizza_index_signals()` with jittered polling. Ensure session restoration from cookies.

- [ ] **Step 3: Enhance GlobalMonitor**
Update `fetch_gdelt_alerts` to use the GDELT Doc API and update `fetch_acled_events` with fatalities-weighted threat scoring.

### Task 3: Orchestration & Intelligence Synthesis

**Files:**
- Modify: `app/core/osint/monitor_manager.py`
- Modify: `app/core/intelligence.py`

- [ ] **Step 1: Update MonitorManager**
Update `refresh_monitor_data()` to orchestrate the new collection flows. Implement the composite threat scoring algorithm (0-100).

- [ ] **Step 2: Update intelligence.py**
Update `ANALYST_PROMPT` to include `osint_signal_context`. Implement `compute_threat_score()` logic for composite weighting.

### Task 4: Telegram Bot Interface & Watchdog

**Files:**
- Modify: `app/bot/telegram_bot.py`

- [ ] **Step 1: Implement Subscriber Capture**
Update `start_command` and other handlers to register `chat_id` in `NewsStore`.

- [ ] **Step 2: Add Commands & Watchdog**
Implement `/monitor` (enhanced), `/world` (full digest), and the `flash_alert_watchdog` background task.

### Task 5: Verification & Testing

- [ ] **Step 1: Run regression tests**
`pytest tests/test_ticker_resolver.py tests/test_nlp_service.py`

- [ ] **Step 2: Run new OSINT tests**
`pytest tests/test_news_store_osint.py tests/test_twitter_monitor.py`
