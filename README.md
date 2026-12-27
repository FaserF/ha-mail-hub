<!-- readme:header-start -->
<!-- ha-marketplace:exclude-start -->
<p align="center">
  <img src="https://opengraph.githubassets.com/1/FaserF/ha-mail-hub" alt="Mail Hub Banner" width="100%">
</p>
<!-- ha-marketplace:exclude-end -->

# Mail Hub

<!-- ha-marketplace:exclude-start -->
[![CI](https://img.shields.io/github/actions/workflow/status/FaserF/ha-mail-hub/ci.yml?label=CI&style=flat-square)](https://github.com/FaserF/ha-mail-hub/actions/workflows/ci.yml)
[![Last Commit](https://img.shields.io/github/last-commit/FaserF/ha-mail-hub?style=flat-square)](https://github.com/FaserF/ha-mail-hub/commits)
[![License](https://img.shields.io/github/license/FaserF/ha-mail-hub?style=flat-square)](LICENSE)
[![Home Assistant Marketplace](https://img.shields.io/badge/HA-Marketplace-blue?style=flat-square)](https://my.home-assistant.io/redirect/marketplace_repository/?repository=FaserF/ha-mail-hub&category=integration)
[![Add to Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=mail_hub)
[![Documentation](https://img.shields.io/badge/docs-Documentation-blue?style=flat-square)](https://faserf.github.io/ha-mail-hub/)
<!-- ha-marketplace:exclude-end -->

Unified unread inbox PWA, multi-provider mail hub (Gmail, Yahoo, GMX, OK.de, Exchange Online), mailbox keepalive, and native MCP server for Home Assistant.

## 🧭 Quick Links

[📖 Docs](https://faserf.github.io/ha-mail-hub/) · [📦 Installation](#-installation) · [🐛 Issues](https://github.com/FaserF/ha-mail-hub/issues) · [🏠 All HA Projects](https://faserf.github.io/hassio-addons/store/) · [🤝 Contributing](#-contributing) · [❤️ Support](#-support-this-project) · [📄 License](#-license)
<!-- readme:header-end -->

<!-- readme:docs-start -->
## 📖 Website, Live Demo & Documentation

> Explore the documentation at **[https://faserf.github.io/ha-mail-hub/](https://faserf.github.io/ha-mail-hub/)** — configuration guides, usage examples, and troubleshooting.

[🛡️ Security](https://faserf.github.io/ha-mail-hub/security/)
<!-- readme:docs-end -->

<!-- readme:custom-start -->
Unified **Mail Hub**, **Unread Inbox PWA**, **Mailbox Keepalive** (GMX Android App via ADB + OK.de IMAP/SMTP), **Invoice/Order Search Service**, and opt-in **Native Streamable HTTP MCP Server** (`/api/mail_hub/mcp`) for Home Assistant (`2026.12.0+`).

## 📧 Supported Providers

| Provider ID | Auth Mode | Defaults | Keepalive |
| :--- | :--- | :--- | :--- |
| `gmail_imap` | App Password / IMAP | `imap.gmail.com:993` / `smtp.gmail.com:587` | Optional |
| `gmail_oauth` | Google OAuth2 (`application_credentials`) | Gmail REST API v1 | Optional |
| `yahoo_imap` | App Password / IMAP | `imap.mail.yahoo.com:993` / `smtp.mail.yahoo.com:587` | Optional |
| `gmx` | App Password / IMAP (+ optional Android ADB) | `imap.gmx.net:993` / `mail.gmx.net:587` | 2d app sync / 30d mail / 12 days/mo |
| `ok_de` | Password / IMAP + SMTP | `imap.ok.de:993` / `smtp.ok.de:587` | 60d IMAP / 90d mail (12-mo limit) |
| `exchange_graph` | Microsoft OAuth2 (`application_credentials`) | Graph API v1.0 (`Mail.ReadWrite`) | Optional |
| `custom_imap` | IMAP / SMTP | User-configured | Optional |

## ⚙️ Setup Guides

### Gmail (App Password)

1. Enable 2-Step Verification on your Google Account.
2. Create an App Password under Google Account -> Security -> App passwords.
3. Add **Mail Hub** -> **Gmail (App Password / IMAP)** with your Gmail address and 16-character App Password.

### Gmail (OAuth2 API)

1. Create an OAuth 2.0 Client ID in Google Cloud Console with the Gmail API enabled.
2. Register the client under **Settings -> Devices & Services -> Application Credentials** for `mail_hub`.
3. Add **Mail Hub** -> **Gmail (OAuth2 API)**.

### Yahoo Mail (2+ Accounts)

1. Generate an App Password in Yahoo Account Security.
2. Add each Yahoo account separately via **Mail Hub** -> **Yahoo Mail (App Password / IMAP)**.

### GMX Mail (+ Optional FreePhone 10-Day App Keepalive)

1. Enable IMAP/POP3 access in GMX webmail settings and generate an App Password.
2. Add **Mail Hub** -> **GMX Mail**.
3. Optionally enter `keepalive_adb_host` (default port `5555`) pointing to an Android device/container running the official GMX Mail app (`de.gmx.mobile.android.mail`, logged in once manually). Mail Hub opens the app, checks login state via `uiautomator`, refreshes the inbox, and can send short random keepalive emails via `SENDTO`/`mailto:` intents.

### OK.de Mail (12-Month Inactivity Guard)

1. Enable IMAP/POP3 access in OK.de webmail settings.
2. Add **Mail Hub** -> **OK.de Mail**. Defaults check IMAP every **60 days** and optionally send a short keepalive email every **90 days** (well under OK.de's 12-month inactivity termination rule).

### Exchange Online (Microsoft Developer Tenant)

1. Register an app in Microsoft Entra ID with delegated permissions `offline_access`, `Mail.ReadWrite`, `Mail.Send`, `User.Read`.
2. Add the Client ID/Secret in Home Assistant **Application Credentials** for `mail_hub`.
3. Add **Mail Hub** -> **Exchange Online / Microsoft 365 (Graph OAuth2)**.

## 🌐 Web-UI & Standalone PWA

- **HA Sidebar Panel:** `/mail-hub` — unified unread inbox across all accounts with account pills, unread badges, keepalive day counters, search, preset chips (`Invoices`, `Orders`, `Receipts`, `Subscriptions`), sandboxed HTML/text reader (`bleach`-sanitized + `<iframe sandbox="">`), Mark Read, Delete, and Sync.
- **Standalone PWA:** `/mail-hub-pwa/` — installable manifest & service worker.

## 🤖 Native MCP Server (`/api/mail_hub/mcp`)

Enable `mcp_enabled` in any Mail Hub account's Options Flow (token auto-generated if empty; optional `mcp_read_only` mode). Exposed MCP tools:

- `mail_hub_list_accounts`
- `mail_hub_list_unread`
- `mail_hub_get_message`
- `mail_hub_search_messages` (`invoices`, `orders`, `receipts`, `subscriptions`)
- `mail_hub_mark_read` *(write)*
- `mail_hub_delete_message` *(write)*
- `mail_hub_sync_now` *(write)*
- `mail_hub_run_keepalive` *(write)*
- `mail_hub_send_mail` *(write)*

## 🛠️ Services (Automations & `ha-finance-hub`)

- `mail_hub.list_unread` (`SupportsResponse.ONLY`)
- `mail_hub.get_message` (`SupportsResponse.ONLY`)
- `mail_hub.mark_read`
- `mail_hub.delete_message`
- `mail_hub.search_messages` (`SupportsResponse.ONLY`) — used by `FaserF/ha-finance-hub` to discover invoices & orders
- `mail_hub.sync_now`
- `mail_hub.run_keepalive`
- `mail_hub.send_mail`

Example automation search call:

```yaml
action: mail_hub.search_messages
data:
  preset: invoices
  since_days: 30
  limit: 25
response_variable: found_invoices
```

## 🧪 Development

```bash
ruff check custom_components tests
ruff format --check custom_components tests
pytest tests/ -v --cov=custom_components.mail_hub
```
<!-- readme:custom-end -->

<!-- readme:install-start -->
<!-- ha-marketplace:exclude-start -->
## 📦 Installation

### Home Assistant Marketplace (fka HACS) (Recommended)

1. Open **Home Assistant Marketplace** (or **HACS**) in Home Assistant.
2. Search for **ha-mail-hub** (or add `https://github.com/FaserF/ha-mail-hub` as a custom repository).
3. Download the integration and restart Home Assistant.
4. Add the integration via **Settings → Devices & Services → Add Integration** (`mail_hub`).

> 💡 **Browse all FaserF Home Assistant integrations & add-ons:** [https://faserf.github.io/hassio-addons/store/](https://faserf.github.io/hassio-addons/store/)

<!-- ha-marketplace:exclude-end -->
<!-- readme:install-end -->

<!-- readme:ecosystem-start -->
## 🌐 FaserF Ecosystem

Part of the **FaserF Home Assistant Ecosystem** — discover more integrations and Supervisor apps in the **[Unified HA Store](https://faserf.github.io/hassio-addons/store/)**.

[Store Listing](https://faserf.github.io/hassio-addons/store/ha-mail-hub/) · [Browse All HA Apps & Integrations](https://faserf.github.io/hassio-addons/store/) · [Optional: HA Sentinel Docs](https://faserf.github.io/ha-sentinel/)
<!-- readme:ecosystem-end -->

<!-- readme:support-start -->
## ❤️ Support This Project

> I maintain this project in my **free time** — bug hunting, new features, and testing on real hardware. Every donation helps keep open-source projects independent and 100% free.

<div align="center">

[![GitHub Sponsors](https://img.shields.io/badge/Sponsor%20on-GitHub-%23EA4AAA?style=for-the-badge&logo=github-sponsors&logoColor=white)](https://github.com/sponsors/FaserF)&nbsp;&nbsp;
[![PayPal](https://img.shields.io/badge/Donate%20via-PayPal-%2300457C?style=for-the-badge&logo=paypal&logoColor=white)](https://paypal.me/FaserF)

</div>

More sponsorship options: [https://github.com/sponsors/FaserF](https://github.com/sponsors/FaserF)
<!-- readme:support-end -->

<!-- readme:footer-start -->
## 🤝 Contributing

Contributions, issues, and feature requests are welcome via the [issues page](https://github.com/FaserF/ha-mail-hub/issues).

## 📄 License

Distributed under the [MIT License](LICENSE).
<!-- readme:footer-end -->
