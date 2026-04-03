Feature Specification: OSINT Geopolitical & "Pizza Index" Monitor
[TLDR]
Goal: Integrate a real-time OSINT layer to monitor global instability via unconventional markers (e.g., "Pizza Index") and X/Twitter trends.
Method: Utilize API-less scraping (Twikit) and open-source intelligence APIs (GDELT/ACLED) to feed a "World Monitor" dashboard.
Output: A new /monitor command in Telegram providing a "Geopolitical Threat Level" assessment synthesized by Gemini.

1. Feature Overview
   This feature expands the "Intelligence" module from purely market-focused analysis to comprehensive Situational Awareness. By tracking unconventional signals that precede official news (like increased late-night activity at diplomatic hubs), the system provides a "lead time" advantage for market-moving geopolitical events.

2. Target OSINT Indicators
   The monitor will aggregate data across four primary domains to calculate a specialized "Risk Score":

Indicator Type
Description
Primary Source
Pizza Index
Spikes in localized food delivery/late-night activity at gov hubs (Pentagon, Kremlin, Colombo HQ).
X (Scraped), Google Maps API (Busy-ness)
X Velocity
Sudden 300%+ increase in keywords like "blackout," "airspace," "mobilization," or "border."
Twikit / Ntscraper
Conflict Data
Real-time quantitative tracking of political violence and protests.
ACLED / GDELT Project
Logistics
Unusual congestion at Jebel Ali (UAE) or Colombo (SL) ports.
MarineTraffic (AIS Data)

3. System Architecture
   A. Data Ingestion Layer (app/core/osint/)
   Scraper Engine: A background task using twikit to fetch global and regional (UAE/SL) trends every 15–30 minutes.
   External API Clients: Specialized connectors for GDELT (Global Knowledge Graph) and ACLED.
   Infrastructure Watcher: Lightweight checks for port congestion or flight diversions.
   B. Analysis & Logic Layer (app/core/intelligence.py)
   Signal Weighting: A scoring algorithm that assigns "Threat Points" based on signal velocity and source reliability.
   Contextual Synthesis: Updated Gemini prompts to ingest "OSINT_SIGNAL_BUFFER" alongside traditional Finnhub news.
   Geospatial Mapping: Correlation of signals to specific geographic coordinates to identify regional clusters.
   C. Presentation Layer (app/bot/telegram_bot.py)
   Command: /monitor
   UI Components:
   Threat Dial: Visual indicator (Green/Yellow/Red/Black).
   Anomaly List: Bullet points of the top 3 unconventional signals detected.
   Macro Verdict: 2-sentence summary of the impact on Sri Lankan and UAE markets.

4. Feature Development Instructions
   Phase 1: Scaffolding
   Environment: Add TWITTER_SESSION_COOKIES and ACLED_API_KEY to .env.example.
   Storage: Extend NewsStore.py with an OSINTBuffer table/dict to store transient social signals (TTL: 24 hours).
   Phase 2: Signal Acquisition
   Keyword Library: Define a JSON dictionary of "High-Alert" keywords for X monitoring.
   Scraper Logic: Implement a get_unconventional_signals() method that identifies "Pizza Index" style anomalies (late-night spikes in specific regions).
   Phase 3: Synthesis Integration
   Prompt Engineering: Modify ANALYST_PROMPT in intelligence.py to recognize OSINT data as a high-priority "Early Warning" input.
   Correlation Logic: Use existing nlp_service.py to cross-reference X rumors with verified GDELT news events.
   Phase 4: Bot Interface
   Command Handler: Register /monitor and /world commands.
   Notification Logic: Auto-push a "FLASH ALERT" if the Threat Level moves from Green to Red within a 60-minute window.

5. Technical Constraints & Privacy
   Privacy-First: No user data is sent to external OSINT APIs; only anonymous keyword queries.
   Rate Limiting: Scrapers must use jittered intervals to avoid X/Twitter rate limits.
   Formatting: Maintain Markdown-only output for mobile readability on Telegram.
