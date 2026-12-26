"""Config flow (IMAP + OAuth2) and options flow for Mail Hub."""

from __future__ import annotations

import logging
import re
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import config_entry_oauth2_flow

from .application_credentials import (
    GOOGLE_AUTH_SERVER,
    MICROSOFT_AUTH_SERVER,
    OAUTH_SCOPES,
)
from .config_flow_schemas import (
    build_imap_schema,
    build_options_schema,
    build_provider_schema,
)
from .const import (
    CONF_ACCOUNT_LABEL,
    CONF_FOLDER,
    CONF_IMAP_HOST,
    CONF_IMAP_PORT,
    CONF_KEEPALIVE_ADB_HOST,
    CONF_KEEPALIVE_ADB_KEY_PATH,
    CONF_KEEPALIVE_ADB_PORT,
    CONF_KEEPALIVE_ENABLED,
    CONF_KEEPALIVE_MAIL_ENABLED,
    CONF_KEEPALIVE_PACKAGE_NAME,
    CONF_KEEPALIVE_TARGET_EMAIL,
    CONF_PASSWORD,
    CONF_PROVIDER,
    CONF_SCAN_INTERVAL_MINUTES,
    CONF_SMTP_HOST,
    CONF_SMTP_PORT,
    CONF_USERNAME,
    DEFAULT_ADB_PORT,
    DEFAULT_FOLDER,
    DEFAULT_GMX_PACKAGE_NAME,
    DEFAULT_IMAP_PORT,
    DEFAULT_PROVIDER,
    DEFAULT_SCAN_INTERVAL_MINUTES,
    DEFAULT_SMTP_PORT,
    DOMAIN,
    PROVIDER_EXCHANGE_GRAPH,
    PROVIDER_GMAIL_OAUTH,
)
from .exceptions import MailAuthError, MailConnectionError
from .mcp_server_base import ensure_ha_mcp_token
from .providers.base import build_provider, get_provider_spec

_LOGGER = logging.getLogger(__name__)
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def is_valid_email(value: str) -> bool:
    """Return True if value looks like a syntactically valid email address."""
    return bool(_EMAIL_RE.match(value.strip()))


class MailHubConfigFlow(
    config_entry_oauth2_flow.AbstractOAuth2FlowHandler, domain=DOMAIN
):
    """Unified Mail Hub config flow supporting IMAP/App-Passwords and OAuth2."""

    DOMAIN = DOMAIN
    VERSION = 1

    def __init__(self) -> None:
        super().__init__()
        self._selected_provider: str = DEFAULT_PROVIDER

    @property
    def logger(self) -> logging.Logger:
        return _LOGGER

    @property
    def extra_authorize_data(self) -> dict[str, Any]:
        scopes = OAUTH_SCOPES.get(self._selected_provider, [])
        data: dict[str, Any] = {"scope": " ".join(scopes)}
        if self._selected_provider == PROVIDER_GMAIL_OAUTH:
            data["access_type"] = "offline"
            data["prompt"] = "consent"
        return data

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return MailHubOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 1: choose mail provider."""
        if user_input is not None:
            spec = get_provider_spec(user_input.get(CONF_PROVIDER))
            self._selected_provider = spec.provider_id
            if spec.auth_mode == "oauth2":
                return await self.async_step_oauth_start()
            return await self.async_step_imap()
        return self.async_show_form(step_id="user", data_schema=build_provider_schema())

    async def async_step_oauth_start(self) -> ConfigFlowResult:
        """Start OAuth2 flow for Gmail or Exchange Online."""
        auth_server = (
            MICROSOFT_AUTH_SERVER
            if self._selected_provider == PROVIDER_EXCHANGE_GRAPH
            else GOOGLE_AUTH_SERVER
        )
        impls = await config_entry_oauth2_flow.async_get_implementations(
            self.hass, self.DOMAIN
        )
        for impl in impls.values():
            if hasattr(impl, "auth_server"):
                impl.auth_server = auth_server
        return await self.async_step_pick_implementation()

    async def async_oauth_create_entry(self, data: dict[str, Any]) -> ConfigFlowResult:
        """Finalize OAuth2 account creation."""
        spec = get_provider_spec(self._selected_provider)
        entry_data = {
            **data,
            CONF_PROVIDER: spec.provider_id,
            CONF_ACCOUNT_LABEL: spec.label,
            CONF_SCAN_INTERVAL_MINUTES: DEFAULT_SCAN_INTERVAL_MINUTES,
        }
        return self.async_create_entry(title=spec.label, data=entry_data)

    def _normalize_imap(self, user_input: dict[str, Any]) -> dict[str, Any]:
        spec = get_provider_spec(self._selected_provider)
        raw_label = str(user_input.get(CONF_ACCOUNT_LABEL) or spec.label).strip()
        clean_label = spec.label if "@" in raw_label else raw_label
        data: dict[str, Any] = {
            CONF_PROVIDER: spec.provider_id,
            CONF_ACCOUNT_LABEL: clean_label,
            CONF_USERNAME: str(user_input.get(CONF_USERNAME) or "").strip(),
            CONF_PASSWORD: str(user_input.get(CONF_PASSWORD) or ""),
            CONF_IMAP_HOST: str(
                user_input.get(CONF_IMAP_HOST) or spec.imap_host
            ).strip(),
            CONF_IMAP_PORT: int(
                user_input.get(CONF_IMAP_PORT, spec.imap_port or DEFAULT_IMAP_PORT)
            ),
            CONF_SMTP_HOST: str(
                user_input.get(CONF_SMTP_HOST) or spec.smtp_host
            ).strip(),
            CONF_SMTP_PORT: int(
                user_input.get(CONF_SMTP_PORT, spec.smtp_port or DEFAULT_SMTP_PORT)
            ),
            CONF_FOLDER: str(user_input.get(CONF_FOLDER) or DEFAULT_FOLDER).strip(),
            CONF_SCAN_INTERVAL_MINUTES: int(
                user_input.get(
                    CONF_SCAN_INTERVAL_MINUTES, DEFAULT_SCAN_INTERVAL_MINUTES
                )
            ),
            CONF_KEEPALIVE_ENABLED: bool(
                user_input.get(CONF_KEEPALIVE_ENABLED, spec.supports_keepalive)
            ),
        }
        if spec.supports_adb_keepalive:
            data[CONF_KEEPALIVE_ADB_HOST] = str(
                user_input.get(CONF_KEEPALIVE_ADB_HOST) or ""
            ).strip()
            data[CONF_KEEPALIVE_ADB_PORT] = int(
                user_input.get(CONF_KEEPALIVE_ADB_PORT, DEFAULT_ADB_PORT)
            )
            data[CONF_KEEPALIVE_PACKAGE_NAME] = str(
                user_input.get(CONF_KEEPALIVE_PACKAGE_NAME) or DEFAULT_GMX_PACKAGE_NAME
            ).strip()
            data[CONF_KEEPALIVE_ADB_KEY_PATH] = str(
                user_input.get(CONF_KEEPALIVE_ADB_KEY_PATH) or ""
            ).strip()
        return data

    async def _async_validate_imap(self, data: dict[str, Any]) -> dict[str, str]:
        if not data[CONF_USERNAME]:
            return {CONF_USERNAME: "invalid_email"}
        if not data[CONF_IMAP_HOST]:
            return {CONF_IMAP_HOST: "cannot_connect"}
        provider = build_provider(self.hass, entry_id="validate", data=data)
        try:
            await provider.async_test_connection()
        except MailAuthError:
            return {"base": "invalid_auth"}
        except MailConnectionError:
            return {"base": "cannot_connect"}
        except Exception:
            _LOGGER.exception("Unexpected error validating IMAP account")
            return {"base": "unknown"}
        return {}

    async def async_step_imap(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure IMAP / App-Password account (Gmail, Yahoo, GMX, OK.de, Custom)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data = self._normalize_imap(user_input)
            errors = await self._async_validate_imap(data)
            if not errors:
                unique_id = f"{data[CONF_PROVIDER]}:{data[CONF_USERNAME].lower()}"
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=data[CONF_ACCOUNT_LABEL], data=data
                )
        return self.async_show_form(
            step_id="imap",
            data_schema=build_imap_schema(self._selected_provider, user_input),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Reconfigure an existing Mail Hub account."""
        entry = self._get_reconfigure_entry()
        self._selected_provider = get_provider_spec(
            entry.data.get(CONF_PROVIDER)
        ).provider_id
        errors: dict[str, str] = {}
        if user_input is not None:
            data = self._normalize_imap(user_input)
            errors = await self._async_validate_imap(data)
            if not errors:
                return self.async_update_reload_and_abort(
                    entry, title=data[CONF_ACCOUNT_LABEL], data_updates=data
                )
        defaults = {**entry.data, **(user_input or {})}
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=build_imap_schema(self._selected_provider, defaults),
            errors=errors,
        )


class MailHubOptionsFlow(OptionsFlow):
    """Per-account options flow (polling, keepalive, and opt-in MCP server)."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        provider_id = get_provider_spec(
            self.config_entry.data.get(CONF_PROVIDER)
        ).provider_id
        errors: dict[str, str] = {}
        if user_input is not None:
            mail_enabled = bool(user_input.get(CONF_KEEPALIVE_MAIL_ENABLED, False))
            target_email = str(
                user_input.get(CONF_KEEPALIVE_TARGET_EMAIL) or ""
            ).strip()
            if mail_enabled and not is_valid_email(target_email):
                errors[CONF_KEEPALIVE_TARGET_EMAIL] = "invalid_email"
            else:
                updated = dict(user_input)
                updated[CONF_KEEPALIVE_TARGET_EMAIL] = target_email
                ensure_ha_mcp_token(updated)
                return self.async_create_entry(data=updated)

        defaults = {**self.config_entry.data, **self.config_entry.options}
        if user_input is not None:
            defaults.update(user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=build_options_schema(defaults, provider_id),
            errors=errors,
        )
