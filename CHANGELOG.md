# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `compare_assets` MCP tool for side-by-side comparison of 2 to 5 assets.
- MCP tools declare titles, read-only annotations and output schemas, return
  structured content, and have time limits.

### Removed

- Hugging Face: FinBERT and BART, the FinSense client, `HUGGINGFACE_TOKEN` and
  the FinSense entry in the Hermes example config.

### Changed

- The default Ollama vision model is `glm-5.3-flash`; `qwen3-vl:235b-cloud` was
  retired. Update `OLLAMA_VISION_MODEL` if your `.env` still names it.
- News sentiment and sector tags come from an Ollama decision model
  (`OLLAMA_DECISION_MODEL`, default `clef-2`). It needs `OLLAMA_API_KEY` with a
  paid plan or usage credits, even when `AI_PROVIDER=gemini`.
  `make configure-check` now tests the key with a real request.
- Without an Ollama key, `/news` and `/mood` show unenriched news instead of
  failing.
- MCP results are compact JSON, and `get_top_movers` and the raw news fallback
  return only the fields an agent needs.

- The MCP server now runs on the official Python SDK, serving protocol
  `2026-07-28` as well as handshake-era clients. JSON-RPC batches are no longer
  accepted.

### Security

- `POST /mcp` rejects foreign `Origin` headers, and without a token rejects
  unknown `Host` headers, closing a DNS rebinding hole. Set `MCP_ALLOWED_HOSTS`
  or `HERMES_MCP_TOKEN` to connect by LAN address.

### Fixed

- Company names such as "shopify" or "airbus" were treated as ticker symbols;
  single words are now looked up on Yahoo Finance first.
- MCP tools reported a failed AI report, vision analysis or stock screener as
  success.
- A sentiment API outage produced a neutral `0.0` consensus score instead of
  none.
- `get_market_intelligence` wrote its briefing without a current price.
- MCP tool arguments were not validated: `analyze: "false"` still ran the
  vision model, and unknown ranges or indicators were silently ignored.
- Chart rendering blocked the API and the Telegram bot for several seconds.
- Aliases such as "wheat", "copper", "cocoa" or "nikkei" resolved to missing or
  unrelated Yahoo symbols.
- `/intel`, `/chat` and the HTTP API briefed the AI without a current price, and
  the API cached provider errors for six hours.
- An OSINT outage was reported as a `Green` threat level; it is now `Unknown`.
- `/analyze` always failed with `Error: 'price'`.

### Added

- Hermes Agent MCP support: 10 market, technical, vision and OSINT tools over
  streamable HTTP (`POST /mcp`) and stdio (`python -m app.mcp.server` or the
  `market-tracker-mcp` console script), with an optional `HERMES_MCP_TOKEN`
  bearer guard.
- `pyproject.toml` defining the project, its console script, and the pytest,
  ruff and mypy configuration.
- CI on GitHub Actions: lint, tests across Python 3.10–3.12 with coverage,
  and a Docker build.
- `Makefile`, `.pre-commit-config.yaml` (including gitleaks), `.editorconfig`,
  `LICENSE` (MIT), `CONTRIBUTING.md`, `SECURITY.md`, `AGENTS.md`, issue forms,
  a PR template and Dependabot.
- `docs/configuration.md` and `docs/architecture.md`.
- `TICKER_CACHE_DIR` to relocate the ChromaDB ticker cache.
- A build-time gate (`RUN python scripts/verify_kaleido.py` in the
  Dockerfile): fails the image build if chart rendering doesn't actually
  work as the runtime user, instead of only failing at the first `/chart`
  request after deploy. It caught the kaleido/choreographer break below on
  its first run.
- `make configure` / `make configure-check` (`app/cli/configure.py`): an
  interactive wizard that writes `.env` with hidden-input prompts (never
  echoed, never shell history), atomic writes, `chmod 600`, automatic
  backups of any existing file, and live credential validation against
  each provider's real API without ever printing a secret value.

### Changed

- Split the 609-line `app/services/main.py` into `app/api/` routers
  (`market`, `ai`, `mcp`, `health`), `app/api/deps.py` and
  `app/bot/application.py`. `main.py` is now a 70-line app factory. The
  OpenAPI surface is unchanged.
- Renamed `WebSocket.py`, `NewsStore.py` and `PricesStore.py` to snake_case;
  class names are unchanged. Added `__init__.py` throughout `app/`.
- Consolidated `markdown/`, `conductor/` and `docs/superpowers/` into a
  single `docs/` tree.
- Rewrote the README; the previous version documented a Streamlit frontend
  that does not exist in this repository and module paths from before the
  `app/` reorganisation.
- Adopted ruff for linting and formatting across the codebase.

### Fixed

- The test suite reported 15 failures of 33: `asyncio_mode = auto` required
  `pytest-asyncio`, which was not a declared dependency. Now 32 pass with 1
  deselected as an integration test.
- Tests no longer read and write the live ChromaDB cache under `./data`.
- A bare `pytest` invocation failed to import `app`; fixed with
  `pythonpath = ["."]`.
- `/api/historical` and `/api/hydrate` returned 500 instead of 404 for
  missing data, because a bare `except Exception` caught the `HTTPException`
  the handler raised itself.
- The OSINT watchdog task is now cancelled on shutdown instead of leaking.
- `ALIAS_RULES` declared 13 keys twice. Every pair mapped to the same value,
  so behaviour is unchanged.
- `zip` in `get_historical_prices` now passes `strict=True`.
- `kaleido==1.2.0` declares `choreographer>=1.1.1` with no upper bound, so a
  clean install today pulls `choreographer==1.4.0`, whose Chromium launch
  API `1.2.0` can't speak — breaking every chart-producing path (`/chart`,
  `/vision`, `/api/vision_analysis`, `/api/hydrate`) on `main` as well as
  this branch. Bumped to `kaleido>=1.5.2`, the first release that correctly
  requires `choreographer>=1.4.0`. Caught by the build-time gate below.
- Hermes Agent UAT pass 1 found five defects, fixed here:
  - `resolve_ticker` ran the fuzzy vector-cache search before the
    literal-ticker shortcut, so an explicit exchange-qualified symbol (e.g.
    `COMB.N0000`, Commercial Bank of Ceylon on the CSE) could be matched
    against an unrelated cached ticker (US `COMB`) whose embedding was
    merely similar. The shortcut now runs first; added CSE aliases for
    `John Keells Holdings`, `Commercial Bank of Ceylon` and other blue
    chips that neither yfinance search nor the LLM fallback resolve well.
  - `get_market_mood`'s technical block (price/SMA20/bullish) was always
    null: `get_synergy_data()` returned early with `"technical": {}`
    whenever no news articles were found — unrelated to whether price data
    existed — and even on the normal path it read `latest.get("SMA_20")`
    and `latest.get("price")`, keys `get_latest_indicators()` never
    returns (it returns lowercase `sma_20` and no raw price at all). Both
    always evaluated to `None`, independent of data availability.
    `consensus_score` is now `None` rather than `0.0` when there's no
    sentiment data to distinguish "no data" from "neutral".
  - `get_top_movers` always returned `quotes: []`: `yfinance>=1.x` removed
    the `Screener` class in favor of a top-level `yf.screen()` function and
    renamed the predefined queries (`gainers` → `day_gainers`, `losers` →
    `day_losers`); the resulting `ImportError` was swallowed to `[]` with a
    success status. Migrated to `yf.screen()` with a legacy-name alias map.
  - `get_osint_threat_assessment` always reported `signal_count: 0`: GDELT's
    Doc API now rejects OR'd query terms that aren't parenthesized, with a
    plain-text (non-JSON) 200 response — the resulting JSON-decode error
    was swallowed to `[]`. Queries are now auto-wrapped in parentheses.
  - `get_market_price` silently returned `quote: {}` with no indication why
    when a resolved symbol had no quote data (e.g. CSE listings yfinance
    doesn't cover); it now adds a `warning` field. FinBERT sentiment errors
    (401s, etc.) now include the real exception message instead of a bare
    `"error"` label.

### Removed

- Dead files: `fix_nlp_service.py`, `fix_nlp_service2.py`,
  `tickerresolversample.py`, and the `test/` directory of stale manual
  scripts that imported modules which had moved.
- Committed agent scratch: `.superpowers/brainstorm/**` and `.todos`.
- Dead background tasks: `yahoo_poller_task` (which referenced an undefined
  `yahoo_symbols` and would have raised `NameError`), `get_current_yahoo_price`,
  `news_fetcher_task` and `cache_cleanup_task` — all already commented out of
  the lifespan.
- Unused dependencies: `fredapi`, `websocket-client` and `ddgs`, plus
  duplicated `python-dotenv` and `duckduckgo-search` entries.

### Known issues

- `historical_cache` and `intelligence_cache` are never evicted, and both are
  keyed on user-controlled input. See `docs/architecture.md`.
- `news_more_callback` in `app/bot/telegram_bot.py` is defined but never
  registered as a handler, so the "more news" button does nothing.

## [1.2.0]

Selectable AI provider with Ollama Cloud support, alongside Gemini.

## [1.1.0]

Hugging Face serverless NLP enrichment and the geopolitical OSINT monitor.

## [1.0.0]

Initial release: FastAPI backend, Telegram bot, ticker resolution with
ChromaDB caching, technical analysis and chart vision.
