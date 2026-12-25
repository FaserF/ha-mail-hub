# AGENTS.md — `FaserF/ha-mail-hub`

> Generic engineering, Git safety, exception hygiene, UTF-8, `<= 500` line limits, Late-2026 toolchain standards,
> and bot identity (`faserf-hermes-agent[bot]`) live centrally in **`faserf-agy-suite`**. Do not duplicate them here.

## Home Assistant Integration (`mail_hub`)

- Domain: `mail_hub` (`integration_type: hub`, `cloud_polling`), HA target: `2026.12.0+`.
- Supports Gmail (IMAP & OAuth2), Yahoo, GMX (IMAP + optional Android ADB keepalive), OK.de (IMAP + 12-month keepalive), Exchange Online (Graph OAuth2), and Custom IMAP.
- Exposes HA Sidebar Panel (`/mail-hub`), Standalone PWA (`/mail-hub-pwa/`), REST API (`/api/mail_hub/v1/`), and opt-in Streamable HTTP MCP (`/api/mail_hub/mcp`).
- Public repository: never commit personal email addresses, tokens, Tailscale/RFC1918 IPs, ADB keys, or local paths.
- Keep `TO_REDACT` and `ISSUE_KEYS_TO_REDACT` updated in `diagnostics.py`.
- Verify with `ruff check custom_components tests`, `ruff format --check custom_components tests`, and `pytest tests/`.
