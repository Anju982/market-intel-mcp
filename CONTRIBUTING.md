# Contributing

## Getting set up

```bash
git clone https://github.com/Anju982/market-tracker-telegrambot.git
cd market-tracker-telegrambot
make dev          # venv + runtime deps + dev deps + pre-commit hooks
cp .env.example .env
```

`make dev` also points `git blame` at `.git-blame-ignore-revs` so the bulk
reformat commit does not show up as the author of every line.

Fill in `.env` before running anything. At minimum you need
`TELEGRAM_BOT_TOKEN` and `FinHubAPI`; see [`docs/configuration.md`](docs/configuration.md)
for the full list and which features each key unlocks.

## Everyday commands

| Command | What it does |
| --- | --- |
| `make test` | Run the suite, skipping tests that need live credentials |
| `make test-all` | Run everything, including `integration`-marked tests |
| `make lint` | `ruff check` plus the format check, exactly as CI runs them |
| `make format` | Apply ruff's fixes and formatting |
| `make run` | Start the API and Telegram bot on port 8000 |
| `make docker-up` | Run the stack in Docker |

## Before you open a pull request

1. `make lint` and `make test` both pass.
2. New behaviour has a test. If it can only be verified against a live API,
   mark it `@pytest.mark.integration` so CI deselects it.
3. Commits are scoped and the message explains *why*, not just what.

## Conventions

**Commit messages** follow [Conventional Commits](https://www.conventionalcommits.org/):
`feat:`, `fix:`, `refactor:`, `docs:`, `test:`, `chore:`, `style:`, `perf:`.
Write the body as prose explaining the reasoning; reviewers can read the diff
for the mechanics.

**Branches** are named `<type>/<short-description>`, e.g.
`feat/hermes-agent-support` or `fix/kaleido-chrome-path`.

**Code style** is enforced by ruff, configured in `pyproject.toml` — do not
hand-format. Modules, functions and variables are `snake_case`; classes are
`PascalCase`.

## Tests and external services

The suite must stay hermetic. Two fixtures in `tests/conftest.py` enforce
this and apply automatically:

- `isolated_ticker_cache` redirects the ChromaDB ticker cache to a temp
  directory via `TICKER_CACHE_DIR`. Without it, `TickerResolver()` reads and
  writes the live cache under `./data`.
- `stub_api_credentials` injects placeholder tokens so code paths that only
  check whether a key is present behave the same on every machine.

If a test genuinely needs a live provider, mark it `integration` rather than
weakening a fixture.

## Where things live

```
app/
├── api/          HTTP routers; deps.py holds shared stores and symbol helpers
├── bot/          Telegram handlers (telegram_bot.py) and wiring (application.py)
├── config/       Symbol maps and category definitions
├── core/         Market data, analysis, AI providers, OSINT monitors
├── internal/     In-process stores for prices, news and OSINT signals
├── mcp/          MCP tool definitions, JSON-RPC protocol, stdio server
└── services/     create_app() and the FastAPI lifespan
```

Routes belong in `app/api/`. `app/services/main.py` only assembles the
application — adding a route handler there is the thing this layout exists to
prevent.

## Security

Never commit real credentials. `.env` is gitignored and a `gitleaks`
pre-commit hook scans staged changes, but neither is a substitute for care.
To report a vulnerability, see [SECURITY.md](SECURITY.md).
