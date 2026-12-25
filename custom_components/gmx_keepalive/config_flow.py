"""Config flow and options flow for GMX Mail Keepalive."""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .adb_client import GmxAdbClient
from .const import (
    ADB_KEY_FILENAME,
    CONF_ACCOUNT_LABEL,
    CONF_ACTIVITY_INTERVAL_DAYS,
    CONF_ADB_HOST,
    CONF_ADB_KEY_PATH,
    CONF_ADB_PORT,
    CONF_CUSTOM_BODY_TEMPLATE,
    CONF_JITTER_MINUTES,
    CONF_MAIL_ENABLED,
    CONF_MAIL_INTERVAL_DAYS,
    CONF_MONTHLY_TARGET_DAYS,
    CONF_NIGHT_PAUSE,
    CONF_PACKAGE_NAME,
    CONF_SUBJECT_PREFIX,
    CONF_TARGET_EMAIL,
    DEFAULT_ACCOUNT_LABEL,
    DEFAULT_ACTIVITY_INTERVAL_DAYS,
    DEFAULT_ADB_PORT,
    DEFAULT_CUSTOM_BODY_TEMPLATE,
    DEFAULT_JITTER_MINUTES,
    DEFAULT_MAIL_ENABLED,
    DEFAULT_MAIL_INTERVAL_DAYS,
    DEFAULT_MONTHLY_TARGET_DAYS,
    DEFAULT_NIGHT_PAUSE,
    DEFAULT_PACKAGE_NAME,
    DEFAULT_SUBJECT_PREFIX,
    DOMAIN,
)
from .exceptions import (
    GmxAdbAuthError,
    GmxAdbConnectionError,
    GmxAppNotInstalledError,
)

_LOGGER = logging.getLogger(__name__)
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def is_valid_email(value: str) -> bool:
    """Return True if value looks like a syntactically valid email address."""
    return bool(_EMAIL_RE.match(value.strip()))


def _build_user_schema(defaults: Mapping[str, Any] | None = None) -> vol.Schema:
    d = defaults or {}
    return vol.Schema(
        {
            vol.Required(
                CONF_ACCOUNT_LABEL,
                default=d.get(CONF_ACCOUNT_LABEL, DEFAULT_ACCOUNT_LABEL),
            ): TextSelector(TextSelectorConfig(type=TextSelectorType.TEXT)),
            vol.Required(CONF_ADB_HOST, default=d.get(CONF_ADB_HOST, "")): TextSelector(
                TextSelectorConfig(type=TextSelectorType.TEXT)
            ),
            vol.Required(
                CONF_ADB_PORT, default=d.get(CONF_ADB_PORT, DEFAULT_ADB_PORT)
            ): NumberSelector(
                NumberSelectorConfig(min=1, max=65535, mode=NumberSelectorMode.BOX)
            ),
            vol.Optional(
                CONF_ADB_KEY_PATH, default=d.get(CONF_ADB_KEY_PATH, "")
            ): TextSelector(TextSelectorConfig(type=TextSelectorType.TEXT)),
            vol.Required(
                CONF_PACKAGE_NAME,
                default=d.get(CONF_PACKAGE_NAME, DEFAULT_PACKAGE_NAME),
            ): TextSelector(TextSelectorConfig(type=TextSelectorType.TEXT)),
            vol.Required(
                CONF_MAIL_ENABLED,
                default=d.get(CONF_MAIL_ENABLED, DEFAULT_MAIL_ENABLED),
            ): BooleanSelector(),
            vol.Optional(
                CONF_TARGET_EMAIL, default=d.get(CONF_TARGET_EMAIL, "")
            ): TextSelector(TextSelectorConfig(type=TextSelectorType.EMAIL)),
            vol.Required(
                CONF_ACTIVITY_INTERVAL_DAYS,
                default=d.get(
                    CONF_ACTIVITY_INTERVAL_DAYS, DEFAULT_ACTIVITY_INTERVAL_DAYS
                ),
            ): NumberSelector(
                NumberSelectorConfig(min=1, max=30, mode=NumberSelectorMode.BOX)
            ),
            vol.Required(
                CONF_MAIL_INTERVAL_DAYS,
                default=d.get(CONF_MAIL_INTERVAL_DAYS, DEFAULT_MAIL_INTERVAL_DAYS),
            ): NumberSelector(
                NumberSelectorConfig(min=1, max=150, mode=NumberSelectorMode.BOX)
            ),
            vol.Required(
                CONF_NIGHT_PAUSE,
                default=d.get(CONF_NIGHT_PAUSE, DEFAULT_NIGHT_PAUSE),
            ): BooleanSelector(),
        }
    )


def _build_options_schema(defaults: Mapping[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(
                CONF_ACTIVITY_INTERVAL_DAYS,
                default=defaults.get(
                    CONF_ACTIVITY_INTERVAL_DAYS, DEFAULT_ACTIVITY_INTERVAL_DAYS
                ),
            ): NumberSelector(
                NumberSelectorConfig(min=1, max=30, mode=NumberSelectorMode.BOX)
            ),
            vol.Required(
                CONF_MONTHLY_TARGET_DAYS,
                default=defaults.get(
                    CONF_MONTHLY_TARGET_DAYS, DEFAULT_MONTHLY_TARGET_DAYS
                ),
            ): NumberSelector(
                NumberSelectorConfig(min=1, max=28, mode=NumberSelectorMode.BOX)
            ),
            vol.Required(
                CONF_MAIL_ENABLED,
                default=defaults.get(CONF_MAIL_ENABLED, DEFAULT_MAIL_ENABLED),
            ): BooleanSelector(),
            vol.Optional(
                CONF_TARGET_EMAIL, default=defaults.get(CONF_TARGET_EMAIL, "")
            ): TextSelector(TextSelectorConfig(type=TextSelectorType.EMAIL)),
            vol.Required(
                CONF_MAIL_INTERVAL_DAYS,
                default=defaults.get(
                    CONF_MAIL_INTERVAL_DAYS, DEFAULT_MAIL_INTERVAL_DAYS
                ),
            ): NumberSelector(
                NumberSelectorConfig(min=1, max=150, mode=NumberSelectorMode.BOX)
            ),
            vol.Required(
                CONF_SUBJECT_PREFIX,
                default=defaults.get(CONF_SUBJECT_PREFIX, DEFAULT_SUBJECT_PREFIX),
            ): TextSelector(TextSelectorConfig(type=TextSelectorType.TEXT)),
            vol.Optional(
                CONF_CUSTOM_BODY_TEMPLATE,
                default=defaults.get(
                    CONF_CUSTOM_BODY_TEMPLATE, DEFAULT_CUSTOM_BODY_TEMPLATE
                ),
            ): TextSelector(
                TextSelectorConfig(type=TextSelectorType.TEXT, multiline=True)
            ),
            vol.Required(
                CONF_NIGHT_PAUSE,
                default=defaults.get(CONF_NIGHT_PAUSE, DEFAULT_NIGHT_PAUSE),
            ): BooleanSelector(),
            vol.Required(
                CONF_JITTER_MINUTES,
                default=defaults.get(CONF_JITTER_MINUTES, DEFAULT_JITTER_MINUTES),
            ): NumberSelector(
                NumberSelectorConfig(min=0, max=360, mode=NumberSelectorMode.BOX)
            ),
        }
    )


class GmxKeepaliveConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle config flow for GMX Mail Keepalive."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow handler."""
        return GmxKeepaliveOptionsFlow()

    def _normalize_input(self, user_input: dict[str, Any]) -> dict[str, Any]:
        return {
            CONF_ACCOUNT_LABEL: str(
                user_input.get(CONF_ACCOUNT_LABEL) or DEFAULT_ACCOUNT_LABEL
            ).strip(),
            CONF_ADB_HOST: str(user_input.get(CONF_ADB_HOST) or "").strip(),
            CONF_ADB_PORT: int(user_input.get(CONF_ADB_PORT, DEFAULT_ADB_PORT)),
            CONF_ADB_KEY_PATH: str(user_input.get(CONF_ADB_KEY_PATH) or "").strip(),
            CONF_PACKAGE_NAME: str(
                user_input.get(CONF_PACKAGE_NAME) or DEFAULT_PACKAGE_NAME
            ).strip(),
            CONF_MAIL_ENABLED: bool(
                user_input.get(CONF_MAIL_ENABLED, DEFAULT_MAIL_ENABLED)
            ),
            CONF_TARGET_EMAIL: str(user_input.get(CONF_TARGET_EMAIL) or "").strip(),
            CONF_ACTIVITY_INTERVAL_DAYS: int(
                user_input.get(
                    CONF_ACTIVITY_INTERVAL_DAYS, DEFAULT_ACTIVITY_INTERVAL_DAYS
                )
            ),
            CONF_MAIL_INTERVAL_DAYS: int(
                user_input.get(CONF_MAIL_INTERVAL_DAYS, DEFAULT_MAIL_INTERVAL_DAYS)
            ),
            CONF_NIGHT_PAUSE: bool(
                user_input.get(CONF_NIGHT_PAUSE, DEFAULT_NIGHT_PAUSE)
            ),
        }

    async def _async_validate(self, data: dict[str, Any]) -> dict[str, str]:
        errors: dict[str, str] = {}
        if data[CONF_MAIL_ENABLED] and not is_valid_email(data[CONF_TARGET_EMAIL]):
            errors[CONF_TARGET_EMAIL] = "invalid_email"
            return errors
        if not data[CONF_ADB_HOST]:
            errors[CONF_ADB_HOST] = "cannot_connect"
            return errors

        key_path = data[CONF_ADB_KEY_PATH] or self.hass.config.path(
            ".storage", ADB_KEY_FILENAME
        )
        client = GmxAdbClient(
            self.hass,
            host=data[CONF_ADB_HOST],
            port=data[CONF_ADB_PORT],
            package_name=data[CONF_PACKAGE_NAME],
            key_path=key_path,
        )
        try:
            await client.async_test_connection()
        except GmxAdbAuthError:
            errors["base"] = "adb_auth_required"
        except GmxAppNotInstalledError:
            errors["base"] = "app_not_installed"
        except GmxAdbConnectionError:
            errors["base"] = "cannot_connect"
        except Exception:
            _LOGGER.exception(
                "Unexpected error validating GMX Keepalive ADB connection"
            )
            errors["base"] = "unknown"
        return errors

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial setup step."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data = self._normalize_input(user_input)
            errors = await self._async_validate(data)
            if not errors:
                unique_id = (
                    f"{data[CONF_ADB_HOST]}:{data[CONF_ADB_PORT]}:"
                    f"{data[CONF_ACCOUNT_LABEL].lower()}"
                )
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=data[CONF_ACCOUNT_LABEL],
                    data=data,
                )

        return self.async_show_form(
            step_id="user",
            data_schema=_build_user_schema(user_input),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle reconfiguration of an existing entry."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = self._normalize_input(user_input)
            errors = await self._async_validate(data)
            if not errors:
                unique_id = (
                    f"{data[CONF_ADB_HOST]}:{data[CONF_ADB_PORT]}:"
                    f"{data[CONF_ACCOUNT_LABEL].lower()}"
                )
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_mismatch()
                return self.async_update_reload_and_abort(
                    entry,
                    title=data[CONF_ACCOUNT_LABEL],
                    data_updates=data,
                )

        defaults = {**entry.data, **(user_input or {})}
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_build_user_schema(defaults),
            errors=errors,
        )


class GmxKeepaliveOptionsFlow(OptionsFlow):
    """Handle options flow for GMX Mail Keepalive."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage scheduling, target email, and message template options."""
        errors: dict[str, str] = {}
        if user_input is not None:
            mail_enabled = bool(user_input.get(CONF_MAIL_ENABLED, DEFAULT_MAIL_ENABLED))
            target_email = str(user_input.get(CONF_TARGET_EMAIL) or "").strip()
            if mail_enabled and not is_valid_email(target_email):
                errors[CONF_TARGET_EMAIL] = "invalid_email"
            else:
                cleaned = {
                    CONF_ACTIVITY_INTERVAL_DAYS: int(
                        user_input[CONF_ACTIVITY_INTERVAL_DAYS]
                    ),
                    CONF_MONTHLY_TARGET_DAYS: int(user_input[CONF_MONTHLY_TARGET_DAYS]),
                    CONF_MAIL_ENABLED: mail_enabled,
                    CONF_TARGET_EMAIL: target_email,
                    CONF_MAIL_INTERVAL_DAYS: int(user_input[CONF_MAIL_INTERVAL_DAYS]),
                    CONF_SUBJECT_PREFIX: str(
                        user_input.get(CONF_SUBJECT_PREFIX) or DEFAULT_SUBJECT_PREFIX
                    ).strip(),
                    CONF_CUSTOM_BODY_TEMPLATE: str(
                        user_input.get(CONF_CUSTOM_BODY_TEMPLATE) or ""
                    ).strip(),
                    CONF_NIGHT_PAUSE: bool(
                        user_input.get(CONF_NIGHT_PAUSE, DEFAULT_NIGHT_PAUSE)
                    ),
                    CONF_JITTER_MINUTES: int(user_input[CONF_JITTER_MINUTES]),
                }
                return self.async_create_entry(data=cleaned)

        defaults = {**self.config_entry.data, **self.config_entry.options}
        if user_input is not None:
            defaults.update(user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=_build_options_schema(defaults),
            errors=errors,
        )
