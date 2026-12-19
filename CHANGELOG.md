# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
