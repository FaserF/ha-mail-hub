# ha-gmx-keepalive

<!-- ha-marketplace:exclude-start -->
[![CI](https://github.com/FaserF/ha-gmx-keepalive/actions/workflows/ci.yml/badge.svg)](https://github.com/FaserF/ha-gmx-keepalive/actions/workflows/ci.yml)
[![License](https://img.shields.io/github/license/FaserF/ha-gmx-keepalive.svg?style=flat-square)](LICENSE)
[![Home Assistant Marketplace (fka HACS)](https://img.shields.io/badge/HA-Marketplace-blue.svg?style=flat-square)](https://my.home-assistant.io/redirect/marketplace_repository/?repository=FaserF/ha-gmx-keepalive&category=integration)
<!-- ha-marketplace:exclude-end -->

Pure-Python Home Assistant integration that connects to an ADB-enabled Android device or container (`adb-shell`) to drive the official **GMX Mail App** (`de.gmx.mobile.android.mail`).

This helps satisfy both:

1. **GMX FreePhone 10-day/month app usage requirement** by periodically opening the official app and performing a pull-to-refresh inbox sync.
2. **6-month mailbox inactivity protection** by optionally sending short, locally generated random keepalive emails to a configurable recipient address via Android `SENDTO`/`mailto:` intents.

No IMAP, SMTP, Playwright, or extra Docker sidecars are required.

## Prerequisites

- Home Assistant `2026.12.0+`
- An Android device or container (e.g., `virtual-android`) reachable over TCP/ADB (default port `5555`)
- The official **GMX Mail App** (`de.gmx.mobile.android.mail`) installed and **logged in once manually** (for example via `scrcpy-web` or directly on the device)

<!-- ha-marketplace:exclude-start -->
## Installation

1. Open **Home Assistant Marketplace** (or **HACS**) and add `https://github.com/FaserF/ha-gmx-keepalive` as a custom integration repository (or copy `custom_components/gmx_keepalive` into your `/config/custom_components/`).
2. Restart Home Assistant.
3. Go to **Settings -> Devices & Services -> Add Integration** and select **GMX Mail Keepalive**.
<!-- ha-marketplace:exclude-end -->

## Configuration

| Option | Default | Description |
| :--- | :--- | :--- |
| `account_label` | `GMX Mail` | Display name for the integration entry |
| `adb_host` | required | Hostname or IP of the Android ADB endpoint |
| `adb_port` | `5555` | TCP ADB port |
| `adb_key_path` | auto | Optional path to ADB RSA keypair (auto-generated in `.storage/gmx_keepalive_adbkey` when empty) |
| `package_name` | `de.gmx.mobile.android.mail` | Android package name |
| `activity_interval_days` | `2` | Days between scheduled app opens & inbox refreshes |
| `monthly_target_days` | `12` | Target active days per calendar month |
| `mail_enabled` | `true` | Enable periodic keepalive emails |
| `target_email` | — | Recipient email address for keepalive emails |
| `mail_interval_days` | `30` | Days between scheduled keepalive emails |
| `subject_prefix` | `GMX Keepalive` | Subject prefix for generated emails |
| `custom_body_template` | empty | Optional message template supporting `{date}`, `{time}`, `{token}` |
| `night_pause` | `true` | Skip scheduled runs between 23:00 and 06:00 local time |
| `jitter_minutes` | `60` | Symmetric random jitter applied to scheduled intervals |

## Entities

- `sensor.*_status` — Current status (`idle`, `ok`, `running`, `login_required`, `adb_error`, `mail_send_failed`)
- `sensor.*_last_activity` — Timestamp of last app activity (`active_days_this_month`, `monthly_target_days`, `next_scheduled_run`)
- `sensor.*_last_mail_sent` — Timestamp of last sent keepalive email (`next_mail_run`, `last_subject`)
- `binary_sensor.*_login_required` — Problem alert when manual login/2FA is required (also creates a Home Assistant repair issue)
- `button.*_run_now` — Triggers an immediate keepalive run (60-second cooldown)

## Services

- `gmx_keepalive.run_activity` — Launch the app, verify login, and refresh the inbox.
- `gmx_keepalive.send_mail` — Send a short keepalive email (optionally overriding `target_email`, `subject`, and `body`).

## Development

```bash
ruff check custom_components tests
ruff format --check custom_components tests
pytest tests/ -v --cov=custom_components.gmx_keepalive
```
