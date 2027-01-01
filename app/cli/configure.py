"""Interactive wizard that securely creates or updates ``.env``.

Secrets are entered with hidden input (never echoed, never a CLI argument,
so they never land in shell history), the resulting file is written
atomically with ``chmod 600``, and any existing file is backed up first.
``--check`` re-reads the file and live-validates each credential against
its real API without ever printing the raw value.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import logging
import os
import re
import secrets
import shutil
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import httpx
from dotenv import dotenv_values

# httpx logs full request URLs (incl. query-string tokens) at INFO.
logging.getLogger("httpx").setLevel(logging.WARNING)

_KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=")


def _repo_root() -> Path:
    for candidate in (Path.cwd(), Path(__file__).resolve().parents[2]):
        if (candidate / ".env.example").exists():
            return candidate
    return Path.cwd()


def _mask(value: str | None) -> str:
    if not value:
        return "(not set)"
    if len(value) <= 6:
        return "*" * len(value)
    return f"{value[:3]}…{value[-2:]}"


@dataclass
class Field:
    key: str
    label: str
    secret: bool = False
    required: bool = False
    default: str = ""
    help: str | None = None
    autogen: bool = False
    condition: Callable[[dict[str, str]], bool] | None = None


REQUIRED_FIELDS = [
    Field(
        "TELEGRAM_BOT_TOKEN",
        "Telegram bot token (from @BotFather)",
        secret=True,
        required=True,
        help="Without it the API still serves, but the bot does not start.",
    ),
    Field(
        "FinHubAPI",
        "Finnhub API token (finnhub.io)",
        secret=True,
        required=True,
        help="Mixed-case name is intentional — it's the literal variable the code reads.",
    ),
]

AI_FIELDS = [
    Field("AI_PROVIDER", "AI provider: 'ollama' or 'gemini'", default="ollama"),
    Field(
        "OLLAMA_API_KEY",
        "Ollama Cloud API key (ollama.com/settings/keys)",
        secret=True,
        required=True,
        condition=lambda a: a.get("AI_PROVIDER", "ollama") == "ollama",
        help="Required when AI_PROVIDER=ollama.",
    ),
    Field(
        "OLLAMA_BASE_URL",
        "Ollama base URL",
        default="https://ollama.com",
        condition=lambda a: a.get("AI_PROVIDER", "ollama") == "ollama",
    ),
    Field(
        "OLLAMA_MODEL",
        "Ollama text model",
        default="gpt-oss:120b",
        condition=lambda a: a.get("AI_PROVIDER", "ollama") == "ollama",
    ),
    Field(
        "OLLAMA_VISION_MODEL",
        "Ollama vision model",
        default="qwen3-vl:235b-cloud",
        condition=lambda a: a.get("AI_PROVIDER", "ollama") == "ollama",
    ),
    Field(
        "OLLAMA_DECISION_MODEL",
        "Ollama decision model for news sentiment",
        default="clef-2",
        condition=lambda a: a.get("AI_PROVIDER", "ollama") == "ollama",
    ),
    Field(
        "GEMINI_API_KEY",
        "Google Gemini API key (aistudio.google.com)",
        secret=True,
        required=True,
        condition=lambda a: a.get("AI_PROVIDER") == "gemini",
        help="Required when AI_PROVIDER=gemini.",
    ),
    Field(
        "GEMINI_MODEL",
        "Gemini model",
        default="gemini-2.5-flash",
        condition=lambda a: a.get("AI_PROVIDER") == "gemini",
    ),
]

NETWORKING_FIELDS = [
    Field(
        "ALLOWED_ORIGINS",
        "Comma-separated CORS origins allowed to call the API",
        help='Leaving this empty blocks every browser origin ([""]). Avoid "*" — allow_credentials is on.',
    ),
    Field(
        "HERMES_MCP_TOKEN",
        "Bearer token required on POST /mcp",
        secret=True,
        autogen=True,
        help="Leave blank to auto-generate a strong token. Leaving it unset entirely disables MCP auth.",
    ),
]

OSINT_FIELDS = [
    Field("TWITTER_SESSION_COOKIES", "twikit session JSON (X/Twitter keyword velocity)", secret=True),
    Field("ACLED_API_KEY", "ACLED API key (acleddata.com)", secret=True),
    Field("ACLED_EMAIL", "ACLED registered email"),
]


def _confirm(prompt: str, default: bool = False) -> bool:
    suffix = "Y/n" if default else "y/N"
    answer = input(f"{prompt} [{suffix}]: ").strip().lower()
    if not answer:
        return default
    return answer in ("y", "yes")


def _ask(field: Field, existing: dict[str, str], collected: dict[str, str]) -> None:
    current = existing.get(field.key) or field.default
    if field.help:
        print(f"  {field.help}")
    marker = " [required]" if field.required and not existing.get(field.key) else ""
    shown = _mask(current) if field.secret else (current or "(not set)")
    prompt_text = f"  {field.key}{marker} [{shown}]: "

    value = getpass.getpass(prompt_text) if field.secret else input(prompt_text)
    value = value.strip()

    if not value:
        if field.autogen and not current:
            value = secrets.token_urlsafe(32)
            print(f"  Generated a new {field.key} — copy it now, it will not be shown again:")
            print(f"    {value}")
        else:
            value = current

    if not value and field.required:
        print(f"  Warning: {field.key} left blank — this degrades functionality until it's set.")

    collected[field.key] = value


def _run_wizard(env_path: Path, template_path: Path | None) -> None:
    existing = dotenv_values(env_path) if env_path.exists() else {}
    collected: dict[str, str] = {}

    print("Market Tracker configuration wizard")
    print("Secrets are hidden as you type and never appear in shell history.\n")

    print("── Required ──")
    for field in REQUIRED_FIELDS:
        _ask(field, existing, collected)

    print("\n── AI provider ──")
    for field in AI_FIELDS:
        if field.condition and not field.condition(collected):
            continue
        _ask(field, existing, collected)

    print("\n── Networking ──")
    for field in NETWORKING_FIELDS:
        _ask(field, existing, collected)

    print()
    if _confirm("Configure optional OSINT monitor signals (Twitter/ACLED)?", default=False):
        print("\n── OSINT monitor ──")
        for field in OSINT_FIELDS:
            _ask(field, existing, collected)

    _write_env(env_path, template_path, existing, collected)


def _serialize(key: str, value: str) -> str:
    if value == "":
        return f'{key}=""'
    if re.search(r'[\s#"\']', value):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'{key}="{escaped}"'
    return f"{key}={value}"


def _write_env(
    env_path: Path,
    template_path: Path | None,
    existing: dict[str, str],
    collected: dict[str, str],
) -> None:
    template_text = template_path.read_text() if template_path and template_path.exists() else ""
    out_lines: list[str] = []
    seen: set[str] = set()

    for line in template_text.splitlines():
        match = _KEY_RE.match(line)
        if match and match.group(1) in collected:
            key = match.group(1)
            out_lines.append(_serialize(key, collected[key]))
            seen.add(key)
        else:
            out_lines.append(line)

    leftover = {k: v for k, v in existing.items() if k not in seen and k not in collected}
    leftover.update({k: v for k, v in collected.items() if k not in seen})
    if leftover:
        out_lines.append("")
        out_lines.append("# ─── Additional settings (not in .env.example) ───")
        for key, value in leftover.items():
            out_lines.append(_serialize(key, value or ""))

    content = "\n".join(out_lines).rstrip("\n") + "\n"

    if env_path.exists():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_path = env_path.with_name(f".env.bak.{stamp}")
        shutil.copy2(env_path, backup_path)
        os.chmod(backup_path, 0o600)
        print(f"\nBacked up existing {env_path.name} to {backup_path.name}")

    fd, tmp_path = tempfile.mkstemp(dir=str(env_path.parent), prefix=".env.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as fh:
            fh.write(content)
        os.chmod(tmp_path, 0o600)
        os.replace(tmp_path, env_path)
    except Exception:
        os.unlink(tmp_path)
        raise

    print(f"Wrote {env_path} (mode 600).")


def _check_telegram(token: str | None) -> bool:
    label = "TELEGRAM_BOT_TOKEN"
    if not token:
        print(f"  {label:<22} not set — the bot will not start")
        return False
    try:
        resp = httpx.get(f"https://api.telegram.org/bot{token}/getMe", timeout=10)
        data = resp.json()
        if data.get("ok"):
            print(f"  {label:<22} ok — @{data['result'].get('username')}")
            return True
        print(f"  {label:<22} FAILED — {data.get('description', 'unknown error')}")
        return False
    except Exception as exc:
        print(f"  {label:<22} FAILED — {exc}")
        return False


def _check_finnhub(token: str | None) -> bool:
    label = "FinHubAPI"
    if not token:
        print(f"  {label:<22} not set — prices and news will not work")
        return False
    try:
        resp = httpx.get("https://finnhub.io/api/v1/quote", params={"symbol": "AAPL", "token": token}, timeout=10)
        data = resp.json()
        if resp.status_code == 200 and "c" in data:
            print(f"  {label:<22} ok")
            return True
        print(f"  {label:<22} FAILED — HTTP {resp.status_code}: {data}")
        return False
    except Exception as exc:
        print(f"  {label:<22} FAILED — {exc}")
        return False


def _check_ollama(api_key: str | None, base_url: str | None) -> bool:
    label = "OLLAMA_API_KEY"
    if not api_key:
        print(f"  {label:<22} not set — required when AI_PROVIDER=ollama")
        return False
    try:
        from app.core.ai_provider import AIClient

        client = AIClient(ollama_api_key=api_key, ollama_base_url=base_url or None, gemini_api_key=None)
        models = asyncio.run(client.list_ollama_models())
        print(f"  {label:<22} ok — {len(models)} model(s) visible")
        return True
    except Exception as exc:
        print(f"  {label:<22} FAILED — {exc}")
        return False


def _check_sentiment(api_key: str | None, base_url: str | None) -> bool:
    """Ask the decision model one question. Listing models does not prove the key works."""
    label = "News sentiment"
    if not api_key:
        print(f"  {label:<22} OLLAMA_API_KEY not set (optional) — news returned unenriched")
        return True
    try:
        from app.core.ai_provider import AIClient

        client = AIClient(ollama_api_key=api_key, ollama_base_url=base_url or None, gemini_api_key=None)
        question = {"type": "noul", "instructions": "Is this a greeting?"}
        asyncio.run(client.decide("Hello", {"greeting": question}))
        print(f"  {label:<22} ok — {client.ollama_decision_model}")
        return True
    except Exception as exc:
        print(f"  {label:<22} FAILED — {exc}")
        return False


def _check_gemini(api_key: str | None) -> bool:
    label = "GEMINI_API_KEY"
    if not api_key:
        print(f"  {label:<22} not set — required when AI_PROVIDER=gemini")
        return False
    try:
        from app.core.ai_provider import AIClient

        client = AIClient(gemini_api_key=api_key)
        if not client.gemini_client:
            print(f"  {label:<22} FAILED — google-genai package not installed")
            return False
        list(client.gemini_client.models.list())
        print(f"  {label:<22} ok")
        return True
    except Exception as exc:
        print(f"  {label:<22} FAILED — {exc}")
        return False


def _check_format(key: str, value: str | None, warn_if_empty: str | None) -> None:
    if not value and warn_if_empty:
        print(f"  {key:<22} not set — {warn_if_empty}")
    elif value:
        print(f"  {key:<22} set")


def _run_check(env_path: Path) -> int:
    if not env_path.exists():
        print(f"{env_path} does not exist. Run without --check to create it.")
        return 1

    values = dotenv_values(env_path)
    print(f"Validating credentials in {env_path}\n")

    ok = True
    ok = _check_telegram(values.get("TELEGRAM_BOT_TOKEN")) and ok
    ok = _check_finnhub(values.get("FinHubAPI")) and ok
    ok = _check_sentiment(values.get("OLLAMA_API_KEY"), values.get("OLLAMA_BASE_URL")) and ok

    provider = (values.get("AI_PROVIDER") or "ollama").strip().lower()
    if provider == "gemini":
        ok = _check_gemini(values.get("GEMINI_API_KEY")) and ok
    else:
        ok = _check_ollama(values.get("OLLAMA_API_KEY"), values.get("OLLAMA_BASE_URL")) and ok

    print()
    _check_format(
        "HERMES_MCP_TOKEN",
        values.get("HERMES_MCP_TOKEN"),
        "MCP auth is DISABLED — /mcp is open to anything that can reach the port.",
    )
    _check_format(
        "ALLOWED_ORIGINS",
        values.get("ALLOWED_ORIGINS"),
        'CORS will block every browser origin ([""]).',
    )

    print("\nAll required credentials verified." if ok else "\nOne or more required credentials failed.")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="market-tracker-configure",
        description="Securely create or update .env, or validate it with --check.",
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        default=None,
        help="Path to the .env file to write/check (default: <repo root>/.env)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Validate the existing .env against each provider's API instead of editing it.",
    )
    args = parser.parse_args(argv)

    repo_root = _repo_root()
    env_path = args.env_file or (repo_root / ".env")

    if args.check:
        return _run_check(env_path)

    try:
        _run_wizard(env_path, repo_root / ".env.example")
    except (KeyboardInterrupt, EOFError):
        print("\nAborted — no changes written.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
