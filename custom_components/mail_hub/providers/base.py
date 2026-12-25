"""Common MailProvider protocol, declarative presets, and provider factory."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

from ..const import (
    ADB_KEY_FILENAME,
    CONF_ACCOUNT_LABEL,
    CONF_FOLDER,
    CONF_IMAP_HOST,
    CONF_IMAP_PORT,
    CONF_KEEPALIVE_ADB_HOST,
    CONF_KEEPALIVE_ADB_KEY_PATH,
    CONF_KEEPALIVE_ADB_PORT,
    CONF_KEEPALIVE_PACKAGE_NAME,
    CONF_PASSWORD,
    CONF_PROVIDER,
    CONF_SMTP_HOST,
    CONF_SMTP_PORT,
    CONF_USERNAME,
    DEFAULT_ADB_PORT,
    DEFAULT_FOLDER,
    DEFAULT_GMX_PACKAGE_NAME,
    DEFAULT_IMAP_PORT,
    DEFAULT_PROVIDER,
    DEFAULT_SMTP_PORT,
    PROVIDER_CUSTOM_IMAP,
    PROVIDER_EXCHANGE_GRAPH,
    PROVIDER_GMAIL_IMAP,
    PROVIDER_GMAIL_OAUTH,
    PROVIDER_GMX,
    PROVIDER_OK_DE,
    PROVIDER_YAHOO_IMAP,
)
from ..models import (
    ActivityResult,
    MailMessageDetail,
    MailMessageSummary,
    MailSendResult,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.config_entry_oauth2_flow import OAuth2Session


@dataclass(frozen=True, slots=True)
class ProviderSpec:
    """Declarative metadata and defaults for a supported mail provider."""

    provider_id: str
    label: str
    auth_mode: str  # "imap" | "oauth2"
    imap_host: str = ""
    imap_port: int = DEFAULT_IMAP_PORT
    smtp_host: str = ""
    smtp_port: int = DEFAULT_SMTP_PORT
    supports_keepalive: bool = False
    supports_adb_keepalive: bool = False
    default_keepalive_days: int = 60
    default_keepalive_mail_days: int = 90
    default_monthly_target_days: int = 0
    default_subject_prefix: str = "Mail Hub Keepalive"
    device_model: str = "Mail Hub Account"


PROVIDER_SPECS: dict[str, ProviderSpec] = {
    PROVIDER_GMAIL_IMAP: ProviderSpec(
        provider_id=PROVIDER_GMAIL_IMAP,
        label="Gmail (App Password / IMAP)",
        auth_mode="imap",
        imap_host="imap.gmail.com",
        smtp_host="smtp.gmail.com",
        device_model="Gmail IMAP",
    ),
    PROVIDER_GMAIL_OAUTH: ProviderSpec(
        provider_id=PROVIDER_GMAIL_OAUTH,
        label="Gmail (OAuth2 API)",
        auth_mode="oauth2",
        device_model="Gmail OAuth2 API",
    ),
    PROVIDER_YAHOO_IMAP: ProviderSpec(
        provider_id=PROVIDER_YAHOO_IMAP,
        label="Yahoo Mail (App Password / IMAP)",
        auth_mode="imap",
        imap_host="imap.mail.yahoo.com",
        smtp_host="smtp.mail.yahoo.com",
        device_model="Yahoo Mail IMAP",
    ),
    PROVIDER_GMX: ProviderSpec(
        provider_id=PROVIDER_GMX,
        label="GMX Mail (IMAP + optional Android ADB Keepalive)",
        auth_mode="imap",
        imap_host="imap.gmx.net",
        smtp_host="mail.gmx.net",
        supports_keepalive=True,
        supports_adb_keepalive=True,
        default_keepalive_days=2,
        default_keepalive_mail_days=30,
        default_monthly_target_days=12,
        default_subject_prefix="GMX Keepalive",
        device_model="GMX Mail + Keepalive",
    ),
    PROVIDER_OK_DE: ProviderSpec(
        provider_id=PROVIDER_OK_DE,
        label="OK.de Mail (IMAP + 12-Month Keepalive)",
        auth_mode="imap",
        imap_host="imap.ok.de",
        smtp_host="smtp.ok.de",
        supports_keepalive=True,
        default_keepalive_days=60,
        default_keepalive_mail_days=90,
        default_monthly_target_days=0,
        default_subject_prefix="OK.de Keepalive",
        device_model="OK.de IMAP + Keepalive",
    ),
    PROVIDER_EXCHANGE_GRAPH: ProviderSpec(
        provider_id=PROVIDER_EXCHANGE_GRAPH,
        label="Exchange Online / Microsoft 365 (Graph OAuth2)",
        auth_mode="oauth2",
        device_model="Exchange Online Graph API",
    ),
    PROVIDER_CUSTOM_IMAP: ProviderSpec(
        provider_id=PROVIDER_CUSTOM_IMAP,
        label="Custom IMAP / SMTP Server",
        auth_mode="imap",
        device_model="Custom IMAP/SMTP",
    ),
}


class MailProvider(Protocol):
    """Unified async interface implemented by every Mail Hub provider."""

    provider_id: str
    account_id: str
    account_label: str

    @property
    def target_label(self) -> str:
        """Human-readable backend endpoint for diagnostics and repair issues."""

    async def async_test_connection(self) -> bool:
        """Verify credentials and server reachability."""

    async def async_fetch_unread(
        self, *, limit: int = 50, folder: str = DEFAULT_FOLDER
    ) -> list[MailMessageSummary]:
        """Return up to `limit` unread message summaries from `folder`."""

    async def async_get_message(
        self, uid: str, *, folder: str = DEFAULT_FOLDER
    ) -> MailMessageDetail:
        """Load full message content with sanitized HTML for `uid`."""

    async def async_mark_read(
        self, uid: str, *, is_read: bool = True, folder: str = DEFAULT_FOLDER
    ) -> bool:
        """Mark message `uid` as read (`is_read=True`) or unread (`False`)."""

    async def async_delete_message(
        self, uid: str, *, folder: str = DEFAULT_FOLDER
    ) -> bool:
        """Delete or move to trash message `uid`."""

    async def async_search_messages(
        self,
        *,
        query: str = "",
        preset: str = "",
        since_days: int = 30,
        limit: int = 50,
        folder: str = DEFAULT_FOLDER,
    ) -> list[MailMessageSummary]:
        """Search messages by free-text query or preset (invoices, orders, etc.)."""

    async def async_run_keepalive(self) -> ActivityResult:
        """Perform provider keepalive activity (ADB app refresh or IMAP check)."""

    async def async_send_mail(
        self, *, target_email: str, subject: str, body: str
    ) -> MailSendResult:
        """Send a short plain-text email."""


def get_provider_spec(provider_id: str | None) -> ProviderSpec:
    """Return ProviderSpec for provider_id, falling back to DEFAULT_PROVIDER."""
    key = str(provider_id or DEFAULT_PROVIDER).strip().lower()
    return PROVIDER_SPECS.get(key, PROVIDER_SPECS[DEFAULT_PROVIDER])


def build_provider(
    hass: HomeAssistant,
    *,
    entry_id: str,
    data: Mapping[str, Any],
    oauth_session: OAuth2Session | None = None,
) -> MailProvider:
    """Instantiate the matching MailProvider backend for a config entry."""
    spec = get_provider_spec(data.get(CONF_PROVIDER))
    label = str(data.get(CONF_ACCOUNT_LABEL) or spec.label)

    if spec.provider_id == PROVIDER_GMAIL_OAUTH:
        if oauth_session is None:
            raise ValueError("Gmail OAuth2 requires an OAuth2Session")
        from .gmail_oauth import GmailOAuthProvider

        return GmailOAuthProvider(
            hass,
            account_id=entry_id,
            account_label=label,
            oauth_session=oauth_session,
        )

    if spec.provider_id == PROVIDER_EXCHANGE_GRAPH:
        if oauth_session is None:
            raise ValueError("Exchange Online Graph requires an OAuth2Session")
        from .exchange_graph import ExchangeGraphProvider

        return ExchangeGraphProvider(
            hass,
            account_id=entry_id,
            account_label=label,
            oauth_session=oauth_session,
        )

    adb_client = None
    adb_host = str(data.get(CONF_KEEPALIVE_ADB_HOST) or "").strip()
    if spec.supports_adb_keepalive and adb_host:
        from ..adb_client import GmxAdbClient

        key_path = str(
            data.get(CONF_KEEPALIVE_ADB_KEY_PATH) or ""
        ).strip() or hass.config.path(".storage", ADB_KEY_FILENAME)
        adb_client = GmxAdbClient(
            hass,
            host=adb_host,
            port=int(data.get(CONF_KEEPALIVE_ADB_PORT, DEFAULT_ADB_PORT)),
            package_name=str(
                data.get(CONF_KEEPALIVE_PACKAGE_NAME) or DEFAULT_GMX_PACKAGE_NAME
            ),
            key_path=key_path,
        )

    from .imap_provider import ImapMailProvider

    return ImapMailProvider(
        hass,
        provider_id=spec.provider_id,
        account_id=entry_id,
        account_label=label,
        username=str(data.get(CONF_USERNAME) or ""),
        password=str(data.get(CONF_PASSWORD) or ""),
        imap_host=str(data.get(CONF_IMAP_HOST) or spec.imap_host),
        imap_port=int(data.get(CONF_IMAP_PORT, spec.imap_port)),
        smtp_host=str(data.get(CONF_SMTP_HOST) or spec.smtp_host),
        smtp_port=int(data.get(CONF_SMTP_PORT, spec.smtp_port)),
        default_folder=str(data.get(CONF_FOLDER) or DEFAULT_FOLDER),
        adb_client=adb_client,
    )
