# AGENTS.md — `FaserF/ha-gmx-keepalive`

> Generic engineering, Git safety, exception hygiene, UTF-8, `<= 500` line limits, Late-2026 toolchain standards,
> and bot identity (`faserf-hermes-agent[bot]`) live centrally in **`faserf-agy-suite`**. Do not duplicate them here.

## Home Assistant Integration (`gmx_keepalive`)

- Domain: `gmx_keepalive` (`local_polling`), HA target: `2026.12.0+`.
- Drives the official GMX Mail Android app (`de.gmx.mobile.android.mail`) over TCP/ADB using `adb-shell>=0.4.4`.
- Public repository: never commit personal email addresses, private domains, Tailscale/RFC1918 IPs, ADB keys, or local paths.
- Keep `ISSUE_KEYS_TO_REDACT` and `TO_REDACT` updated in `diagnostics.py`.
- Verify with `ruff check custom_components tests`, `ruff format --check custom_components tests`, and `pytest tests/`.
