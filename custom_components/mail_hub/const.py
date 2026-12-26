"""Constants for the Mail Hub integration."""

from __future__ import annotations

DOMAIN = "mail_hub"
DEFAULT_NAME = "Mail Hub"

# Providers
PROVIDER_GMAIL_IMAP = "gmail_imap"
PROVIDER_GMAIL_OAUTH = "gmail_oauth"
PROVIDER_YAHOO_IMAP = "yahoo_imap"
PROVIDER_GMX = "gmx"
PROVIDER_OK_DE = "ok_de"
PROVIDER_EXCHANGE_GRAPH = "exchange_graph"
PROVIDER_CUSTOM_IMAP = "custom_imap"
DEFAULT_PROVIDER = PROVIDER_GMAIL_IMAP

# Config keys
CONF_PROVIDER = "provider"
CONF_ACCOUNT_LABEL = "account_label"
CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_IMAP_HOST = "imap_host"
CONF_IMAP_PORT = "imap_port"
CONF_SMTP_HOST = "smtp_host"
CONF_SMTP_PORT = "smtp_port"
CONF_FOLDER = "folder"
CONF_SCAN_INTERVAL_MINUTES = "scan_interval_minutes"
CONF_MAX_UNREAD = "max_unread"
CONF_NIGHT_PAUSE = "night_pause"

# Keepalive config keys (optional per account, e.g. GMX ADB or OK.de IMAP)
CONF_KEEPALIVE_ENABLED = "keepalive_enabled"
CONF_KEEPALIVE_INTERVAL_DAYS = "keepalive_interval_days"
CONF_KEEPALIVE_MAIL_ENABLED = "keepalive_mail_enabled"
CONF_KEEPALIVE_MAIL_INTERVAL_DAYS = "keepalive_mail_interval_days"
CONF_KEEPALIVE_TARGET_EMAIL = "keepalive_target_email"
CONF_KEEPALIVE_MONTHLY_TARGET_DAYS = "keepalive_monthly_target_days"
CONF_KEEPALIVE_SUBJECT_PREFIX = "keepalive_subject_prefix"
CONF_KEEPALIVE_BODY_TEMPLATE = "keepalive_body_template"
CONF_KEEPALIVE_ADB_HOST = "keepalive_adb_host"
CONF_KEEPALIVE_ADB_PORT = "keepalive_adb_port"
CONF_KEEPALIVE_ADB_KEY_PATH = "keepalive_adb_key_path"
CONF_KEEPALIVE_PACKAGE_NAME = "keepalive_package_name"

# Opt-in native Streamable HTTP MCP server (/api/mail_hub/mcp)
CONF_MCP_ENABLED = "mcp_enabled"
CONF_MCP_API_TOKEN = "mcp_api_token"
CONF_MCP_READ_ONLY = "mcp_read_only"

# Defaults
DEFAULT_FOLDER = "INBOX"
DEFAULT_SCAN_INTERVAL_MINUTES = 10
MIN_SCAN_INTERVAL_MINUTES = 1
MAX_SCAN_INTERVAL_MINUTES = 1440
DEFAULT_MAX_UNREAD = 50
DEFAULT_IMAP_PORT = 993
DEFAULT_SMTP_PORT = 587
DEFAULT_ADB_PORT = 5555
DEFAULT_GMX_PACKAGE_NAME = "de.gmx.mobile.android.mail"
DEFAULT_JITTER_MINUTES = 60
MANUAL_RUN_COOLDOWN_SECONDS = 60
NIGHT_PAUSE_START_HOUR = 23
NIGHT_PAUSE_END_HOUR = 6
NETWORK_TIMEOUT_SECONDS = 25
BODY_CACHE_TTL_SECONDS = 300
STORAGE_VERSION = 1
ADB_KEY_FILENAME = "mail_hub_adbkey"
REMOTE_DUMP_PATH = "/sdcard/window_dump.xml"
UI_SETTLE_SECONDS = 3.0
UI_SYNC_SECONDS = 3.0

# Status constants
STATUS_OK = "ok"
STATUS_IDLE = "idle"
STATUS_SYNCING = "syncing"
STATUS_AUTH_REQUIRED = "auth_required"
STATUS_ERROR = "error"
STATUS_KEEPALIVE_OK = "keepalive_ok"
STATUS_LOGIN_REQUIRED = "login_required"

# Search presets (shared by Services, Web-UI, MCP, and ha-finance-hub)
SEARCH_PRESETS: dict[str, tuple[str, ...]] = {
    "invoices": (
        "rechnung",
        "invoice",
        "beleg",
        "abrechnung",
        "faktura",
        "payment due",
    ),
    "orders": (
        "bestellung",
        "order",
        "versand",
        "lieferung",
        "tracking",
        "sendungsverfolgung",
    ),
    "receipts": (
        "quittung",
        "receipt",
        "zahlungsbestätigung",
        "kassenbon",
        "zahlung erhalten",
    ),
    "subscriptions": (
        "abo",
        "subscription",
        "verlängerung",
        "mitgliedschaft",
        "renewal",
    ),
}

# Services
SERVICE_LIST_UNREAD = "list_unread"
SERVICE_GET_MESSAGE = "get_message"
SERVICE_MARK_READ = "mark_read"
SERVICE_DELETE_MESSAGE = "delete_message"
SERVICE_SEARCH_MESSAGES = "search_messages"
SERVICE_SYNC_NOW = "sync_now"
SERVICE_RUN_KEEPALIVE = "run_keepalive"
SERVICE_SEND_MAIL = "send_mail"

# Panel & Standalone PWA
PANEL_URL_PATH = "mail-hub"
PANEL_TITLE = "Mail Hub"
PANEL_ICON = "mdi:email-multiple"
PANEL_JS_URL = "/api/mail_hub/static/panel/mail-hub-panel.js"
PWA_URL_PREFIX = "/mail-hub-pwa"

# Platforms & Repair issues
PLATFORMS = ("sensor", "binary_sensor", "button", "update")
ISSUE_AUTH_PREFIX = "auth_required"
ISSUE_APP_MISSING_PREFIX = "app_not_installed"
