"""Constants for the GMX Mail Keepalive integration."""

from __future__ import annotations

DOMAIN = "gmx_keepalive"
DEFAULT_NAME = "GMX Mail Keepalive"
DEFAULT_ACCOUNT_LABEL = "GMX Mail"

DEFAULT_ADB_PORT = 5555
DEFAULT_PACKAGE_NAME = "de.gmx.mobile.android.mail"
DEFAULT_ACTIVITY_INTERVAL_DAYS = 2
DEFAULT_MONTHLY_TARGET_DAYS = 12
DEFAULT_MAIL_ENABLED = True
DEFAULT_MAIL_INTERVAL_DAYS = 30
DEFAULT_SUBJECT_PREFIX = "GMX Keepalive"
DEFAULT_CUSTOM_BODY_TEMPLATE = ""
DEFAULT_NIGHT_PAUSE = True
DEFAULT_JITTER_MINUTES = 60

NIGHT_PAUSE_START_HOUR = 23
NIGHT_PAUSE_END_HOUR = 6
MANUAL_RUN_COOLDOWN_SECONDS = 60
ADB_TIMEOUT_SECONDS = 15
UI_SETTLE_SECONDS = 3.0
UI_SYNC_SECONDS = 3.0
STORAGE_VERSION = 1
ADB_KEY_FILENAME = "gmx_keepalive_adbkey"
REMOTE_DUMP_PATH = "/sdcard/window_dump.xml"

CONF_ADB_HOST = "adb_host"
CONF_ADB_PORT = "adb_port"
CONF_ADB_KEY_PATH = "adb_key_path"
CONF_ACCOUNT_LABEL = "account_label"
CONF_PACKAGE_NAME = "package_name"
CONF_ACTIVITY_INTERVAL_DAYS = "activity_interval_days"
CONF_MONTHLY_TARGET_DAYS = "monthly_target_days"
CONF_MAIL_ENABLED = "mail_enabled"
CONF_TARGET_EMAIL = "target_email"
CONF_MAIL_INTERVAL_DAYS = "mail_interval_days"
CONF_SUBJECT_PREFIX = "subject_prefix"
CONF_CUSTOM_BODY_TEMPLATE = "custom_body_template"
CONF_NIGHT_PAUSE = "night_pause"
CONF_JITTER_MINUTES = "jitter_minutes"

STATUS_IDLE = "idle"
STATUS_OK = "ok"
STATUS_RUNNING = "running"
STATUS_LOGIN_REQUIRED = "login_required"
STATUS_ADB_ERROR = "adb_error"
STATUS_MAIL_SEND_FAILED = "mail_send_failed"

SERVICE_RUN_ACTIVITY = "run_activity"
SERVICE_SEND_MAIL = "send_mail"

ATTR_ENTRY_ID = "entry_id"
ATTR_TARGET_EMAIL = "target_email"
ATTR_SUBJECT = "subject"
ATTR_BODY = "body"

ISSUE_LOGIN_REQUIRED_PREFIX = "login_required"
ISSUE_APP_NOT_INSTALLED_PREFIX = "app_not_installed"

PLATFORMS = ("sensor", "binary_sensor", "button")
