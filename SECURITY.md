# Security Policy

## Reporting a vulnerability

Please do not open a public issue for security problems. Report them through
GitHub's [private vulnerability reporting](https://github.com/Anju982/market-tracker-telegrambot/security/advisories/new),
or email anjana@lynearwealth.com.

Include what you did, what happened, and the impact you believe it has.
Expect an acknowledgement within 72 hours.

## Supported versions

Only the `main` branch receives security fixes.

## Operational notes

This service holds credentials for Telegram, Finnhub, Hugging Face, and
whichever AI provider is active. A few deployment points are worth calling
out:

- **`.env` is the only place secrets belong.** It is gitignored and excluded
  from the Docker build context. Never bake keys into the image.
- **The MCP endpoint is unauthenticated by default.** `POST /mcp` exposes
  every market and OSINT tool. Set `HERMES_MCP_TOKEN` before binding the port
  to anything beyond localhost; without it the bearer check is skipped
  entirely. See [`docs/integrations/hermes-agent.md`](docs/integrations/hermes-agent.md).
- **CORS is driven by `ALLOWED_ORIGINS`.** An unset value yields `[""]`,
  which blocks browser origins. Set it explicitly rather than using `*` when a
  frontend needs access, since `allow_credentials=True` is on.
- **The Telegram bot answers anyone who finds it.** There is no allowlist on
  commands. If that matters for your deployment, add one before sharing the
  bot handle.
