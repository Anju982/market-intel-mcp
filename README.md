# Market Tracker (GCP Optimized)

A real-time market backend built with FastAPI that tracks live prices for Commodities, Bonds, Indices, and Cryptocurrencies, accessible via Telegram.

### 📸 Telegram Bot & Market AI
Live global market tracking via Telegram with multimodal insight synthesis.

## 🚀 Key Features
- **Real-time Feeds**: Live prices from Finnhub & Yahoo Finance.
- **Natural Language Ticker Resolution**: Supports queries like `/price natural gas` or `saudi aramco` via a smart resolver with **dynamic search discovery**, selectable LLM fallback, and ChromaDB vector caching.
- **Serverless NLP Enrichment**: Integrated Hugging Face Inference API for real-time sentiment analysis and sector categorization without local memory overhead.
- **Dynamic Learning**: The bot automatically "discovers" tickers for brands (e.g., "Sony", "Starbucks") using market search and caches them for future O(1) retrieval.
- **Telegram Interface**: Comprehensive suite of commands for market data and analysis.
- **Selectable AI Provider**: Switch between **Ollama Cloud** (`https://ollama.com/api`, default) and **Google Gemini** via `.env` (`AI_PROVIDER`) or `/provider` at runtime.
- **Hermes Agent MCP Supporter**: Exposes market data, technicals, chart vision, and OSINT tools via MCP (`POST /mcp` HTTP and `python -m app.mcp.server` stdio) with a ready-to-install skill in [hermes/SKILL.md](hermes/SKILL.md).
- **Multimodal AI**: Technical chart analysis via Ollama Cloud Vision (`qwen3-vl:235b-cloud`) or Gemini.
- **Market Intelligence**: Automated news synthesis and interactive analyst chat.

## 🤖 Bot Commands
- `/price <asset>` - Get real-time price and summary.
- `/news <asset>` - Fetch 15 latest news articles with AI sentiment and sector tags.
- `/mood <asset>` - Get a high-density "vibe check" (Aggregated News + Technical Sentiment).
- `/aliases` - List all pre-defined and cached market aliases.
- `/intel <asset>` - Generate AI market intelligence synthesis.
- `/analyze <asset>` - Detailed technical and fundamental analysis.
- `/vision <asset>` - Multimodal AI analysis of technical charts.
- `/chart <asset>` - Generate a high-resolution technical chart.
- `/chat <query>` - Interactive chat with the Market AI Analyst.
- `/resolve <name>` - Test the ticker resolution logic.
- `/calendar` - View upcoming economic events.
- `/dividends <asset>` - Check dividend history and yield.
- `/sentiment <asset>` - Analyze analyst ratings and AI news sentiment.
- `/movers` - List top market gainers and losers.
- `/provider` - View or switch active AI provider (`ollama` / `gemini`) and Ollama Cloud models.

## 🛠️ Quick Start
1. **Env Setup**: Copy `.env.example` to `.env` and fill in:
   - `TELEGRAM_BOT_TOKEN`
   - `AI_PROVIDER` (`ollama` or `gemini`)
   - `OLLAMA_API_KEY` (plus optional `OLLAMA_MODEL`, `OLLAMA_VISION_MODEL`) and/or `GEMINI_API_KEY`
   - `HUGGINGFACE_TOKEN`
   - `FinHubAPI`
2. **Install**: `pip install -r requirements.txt`
3. **Run**: `./start.sh` (Starts the FastAPI backend & Telegram Bot)

2. **Run with Docker Compose:**
   ```bash
   docker-compose up --build
   ```
   - Dashboard: `http://localhost:8501`
   - API Docs: `http://localhost:8000/docs`

## ☁️ Deployment on GCP Free Tier (Compute Engine)

The best way to run this for free 24/7 is on a **Google Compute Engine `e2-micro`** instance.

1. **Create an Instance:**
   - **Region:** `us-central1` (Iowa), `us-west1` (Oregon), or `us-east1` (South Carolina).
   - **Machine Type:** `e2-micro` (2 vCPU, 1GB RAM).
   - **Firewall:** Allow HTTP traffic.

2. **Setup on VM:**
   ```bash
   sudo apt-get update
   sudo apt-get install -y docker.io docker-compose
   ```

3. **Deploy:**
   - Clone the repo on the VM.
   - Run `docker-compose up -d`.

## 🛠 Project Structure

- **`main.py`**: Optimized FastAPI backend managing API endpoints, background tasks, and the `/api/hydrate` orchestration pipeline.
- **`app/bot/telegram_bot.py`**: Implementation of the Telegram bot interface and command handlers.
- **`app/core/ticker_resolver.py`**: Smart ticker resolution with alias rules, dynamic derivation, and LLM fallback.
- **`app/core/ticker_cache.py`**: Local ChromaDB vector cache for instant ticker resolution.
- **`app/core/nlp_service.py`**: Asynchronous client for Hugging Face serverless NLP (Sentiment, Categorization).
- **`PricesStore.py`**: In-memory store for live market prices.
- **`WebSocket.py`**: Persistent WebSocket connection to Finnhub.
- **`news.py` & `NewsStore.py`**: Fetches and manages real-time news articles.
- **`historical.py`**: Fetches historical data using Yahoo Finance.
- **`technical.py`**: Computes and visualizes technical indicators.
- **`intelligence.py`**: Synthesizes market signals, news, and macro factors using Gemini.
- **`vision_agent.py`**: Automated chart generation and multimodal vision reasoning via Gemini.

## 🛠 Tech Stack
- **Backend:** FastAPI, `websockets`, `yfinance`, `huggingface-hub`.
- **Bot Framework:** `python-telegram-bot`.
- **AI Models:** Ollama Cloud (`gpt-oss:120b`, `qwen3-vl:235b-cloud`) or Gemini (`gemini-2.5-flash`), Hugging Face (`FinBERT`, `BART`).
- **Vector Database:** ChromaDB (for ticker caching).
- **Frontend:** Streamlit, `plotly`.
- **Infrastructure:** Docker, GCP (e2-micro).

## 🔧 Troubleshooting

### 📊 Kaleido Chrome Error
If you see `Chart error: Kaleido requires Google Chrome to be installed` (especially on a GCP server or Docker), it means the system is missing the headless browser needed for chart rendering.

**Fix for Docker:**
The provided `Dockerfile` already includes the necessary dependencies. Ensure you rebuild your image:
```bash
docker-compose up --build -d
```

**Fix for GCP VM (Non-Docker):**
Run the following commands on your server:
```bash
sudo apt-get update && sudo apt-get install -y libnss3 libatk-bridge2.0-0 libcups2 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 libxkbcommon0 libpango-1.0-0 libcairo2 libasound2 libpangocairo-1.0-0 libxshmfence1 libx11-xcb1 xvfb
pip install kaleido==1.2.0
plotly_get_chrome
```

**Verify:**
Run `python3 scripts/verify_kaleido.py` to confirm the fix.
