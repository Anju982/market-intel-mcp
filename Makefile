.DEFAULT_GOAL := help
.PHONY: help install dev lint format test test-all run docker-build docker-up configure configure-check clean

PYTHON ?= python3
VENV   ?= .venv
BIN     = $(VENV)/bin

help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

install: ## Create the venv and install runtime dependencies
	$(PYTHON) -m venv $(VENV)
	$(BIN)/pip install -U pip
	$(BIN)/pip install -r requirements.txt

dev: install ## Install dev dependencies and the pre-commit hooks
	$(BIN)/pip install -r requirements-dev.txt
	$(BIN)/pre-commit install
	git config blame.ignoreRevsFile .git-blame-ignore-revs

lint: ## Run ruff check and the format check
	$(BIN)/ruff check app tests scripts
	$(BIN)/ruff format --check app tests scripts

format: ## Apply ruff fixes and formatting
	$(BIN)/ruff check --fix app tests scripts
	$(BIN)/ruff format app tests scripts

test: ## Run the test suite without integration tests
	$(BIN)/pytest -m "not integration"

test-all: ## Run every test, including those needing live credentials
	$(BIN)/pytest

run: ## Start the API and Telegram bot locally
	./start.sh

configure: ## Interactively create or update .env with hidden-input prompts
	$(BIN)/python -m app.cli.configure

configure-check: ## Validate .env credentials against each provider's API
	$(BIN)/python -m app.cli.configure --check

docker-build: ## Build the container image
	docker compose build

docker-up: ## Start the stack in the background
	docker compose up -d

clean: ## Remove caches and build artifacts
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	rm -rf .pytest_cache .ruff_cache .mypy_cache .coverage htmlcov build dist *.egg-info
