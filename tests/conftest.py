"""Shared pytest fixtures.

Keeps the suite hermetic: no test should reach a live API or mutate the
ticker cache that the running application persists under ./data.
"""

import os
from pathlib import Path

import pytest


@pytest.fixture(scope="session", autouse=True)
def isolated_ticker_cache(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Redirect the ChromaDB ticker cache into a throwaway session directory.

    TickerResolver() constructs a TickerCache() with no arguments, so without
    this the suite reads and writes ./data/ticker_cache, leaking state between
    runs and polluting the deployed cache.
    """
    cache_dir = tmp_path_factory.mktemp("ticker_cache")
    os.environ["TICKER_CACHE_DIR"] = str(cache_dir)
    return cache_dir


@pytest.fixture(autouse=True)
def stub_decision_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep news sentiment from calling Ollama."""

    async def unavailable(*_args: object) -> dict:
        raise RuntimeError("stubbed")

    monkeypatch.setattr("app.core.ai_provider.AIClient.decide", unavailable)
    # Drop any client built before the placeholder credentials below were set.
    monkeypatch.setattr("app.core.ai_provider._ai_client", None)


@pytest.fixture(autouse=True)
def stub_api_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    """Provide placeholder credentials so code paths that merely check for a
    token behave consistently, whether or not the developer has a real .env."""
    for var in ("OLLAMA_API_KEY", "FinHubAPI", "TELEGRAM_BOT_TOKEN"):
        monkeypatch.setenv(var, os.getenv(var) or "test-token")
