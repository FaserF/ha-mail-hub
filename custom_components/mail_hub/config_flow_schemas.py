"""Voluptuous schemas for Mail Hub config flow and options flow."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_ACCOUNT_LABEL,
    CONF_FOLDER,
    CONF_IMAP_HOST,
    CONF_IMAP_PORT,
    CONF_KEEPALIVE_ADB_HOST,
    CONF_KEEPALIVE_ADB_KEY_PATH,
    CONF_KEEPALIVE_ADB_PORT,
    CONF_KEEPALIVE_BODY_TEMPLATE,
    CONF_KEEPALIVE_ENABLED,
    CONF_KEEPALIVE_INTERVAL_DAYS,
    CONF_KEEPALIVE_MAIL_ENABLED,
    CONF_KEEPALIVE_MAIL_INTERVAL_DAYS,
    CONF_KEEPALIVE_MONTHLY_TARGET_DAYS,
    CONF_KEEPALIVE_PACKAGE_NAME,
    CONF_KEEPALIVE_SUBJECT_PREFIX,
    CONF_KEEPALIVE_TARGET_EMAIL,
    CONF_MAX_UNREAD,
    CONF_MCP_API_TOKEN,
    CONF_MCP_ENABLED,
    CONF_MCP_READ_ONLY,
    CONF_NIGHT_PAUSE,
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
    DEFAULT_MAX_UNREAD,
    DEFAULT_PROVIDER,
    DEFAULT_SCAN_INTERVAL_MINUTES,
    DEFAULT_SMTP_PORT,
    MAX_SCAN_INTERVAL_MINUTES,
    MIN_SCAN_INTERVAL_MINUTES,
)
from .providers.base import PROVIDER_SPECS, get_provider_spec


def _num(min_val: int, max_val: int) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(min=min_val, max=max_val, mode=NumberSelectorMode.BOX)
    )


def _text(
    text_type: TextSelectorType = TextSelectorType.TEXT, *, multiline: bool = False
) -> TextSelector:
    return TextSelector(TextSelectorConfig(type=text_type, multiline=multiline))


def build_provider_schema(default_provider: str = DEFAULT_PROVIDER) -> vol.Schema:
    options = [
        SelectOptionDict(value=spec.provider_id, label=spec.label)
        for spec in PROVIDER_SPECS.values()
    ]
    return vol.Schema(
        {
            vol.Required(CONF_PROVIDER, default=default_provider): SelectSelector(
                SelectSelectorConfig(options=options, mode=SelectSelectorMode.LIST)
            )
        }
    )


def build_imap_schema(
    provider_id: str, defaults: Mapping[str, Any] | None = None
) -> vol.Schema:
    d = defaults or {}
    spec = get_provider_spec(provider_id)
    schema: dict[Any, Any] = {
        vol.Required(
            CONF_ACCOUNT_LABEL, default=d.get(CONF_ACCOUNT_LABEL, spec.label)
        ): _text(),
        vol.Required(CONF_USERNAME, default=d.get(CONF_USERNAME, "")): _text(
            TextSelectorType.EMAIL
        ),
        vol.Required(CONF_PASSWORD, default=d.get(CONF_PASSWORD, "")): _text(
            TextSelectorType.PASSWORD
        ),
        vol.Required(
            CONF_IMAP_HOST, default=d.get(CONF_IMAP_HOST, spec.imap_host)
        ): _text(),
        vol.Required(
            CONF_IMAP_PORT,
            default=d.get(CONF_IMAP_PORT, spec.imap_port or DEFAULT_IMAP_PORT),
        ): _num(1, 65535),
        vol.Optional(
            CONF_SMTP_HOST, default=d.get(CONF_SMTP_HOST, spec.smtp_host)
        ): _text(),
        vol.Optional(
            CONF_SMTP_PORT,
            default=d.get(CONF_SMTP_PORT, spec.smtp_port or DEFAULT_SMTP_PORT),
        ): _num(1, 65535),
        vol.Required(CONF_FOLDER, default=d.get(CONF_FOLDER, DEFAULT_FOLDER)): _text(),
        vol.Required(
            CONF_SCAN_INTERVAL_MINUTES,
            default=d.get(CONF_SCAN_INTERVAL_MINUTES, DEFAULT_SCAN_INTERVAL_MINUTES),
        ): _num(MIN_SCAN_INTERVAL_MINUTES, MAX_SCAN_INTERVAL_MINUTES),
    }
    if spec.supports_keepalive:
        schema[
            vol.Required(
                CONF_KEEPALIVE_ENABLED,
                default=d.get(CONF_KEEPALIVE_ENABLED, True),
            )
        ] = BooleanSelector()
    if spec.supports_adb_keepalive:
        schema[
            vol.Optional(
                CONF_KEEPALIVE_ADB_HOST, default=d.get(CONF_KEEPALIVE_ADB_HOST, "")
            )
        ] = _text()
        schema[
            vol.Optional(
                CONF_KEEPALIVE_ADB_PORT,
                default=d.get(CONF_KEEPALIVE_ADB_PORT, DEFAULT_ADB_PORT),
            )
        ] = _num(1, 65535)
        schema[
            vol.Optional(
                CONF_KEEPALIVE_PACKAGE_NAME,
                default=d.get(CONF_KEEPALIVE_PACKAGE_NAME, DEFAULT_GMX_PACKAGE_NAME),
            )
        ] = _text()
        schema[
            vol.Optional(
                CONF_KEEPALIVE_ADB_KEY_PATH,
                default=d.get(CONF_KEEPALIVE_ADB_KEY_PATH, ""),
            )
        ] = _text()
    return vol.Schema(schema)


def build_options_schema(defaults: Mapping[str, Any], provider_id: str) -> vol.Schema:
    spec = get_provider_spec(provider_id)
    schema: dict[Any, Any] = {
        vol.Required(
            CONF_SCAN_INTERVAL_MINUTES,
            default=defaults.get(
                CONF_SCAN_INTERVAL_MINUTES, DEFAULT_SCAN_INTERVAL_MINUTES
            ),
        ): _num(MIN_SCAN_INTERVAL_MINUTES, MAX_SCAN_INTERVAL_MINUTES),
        vol.Required(
            CONF_MAX_UNREAD,
            default=defaults.get(CONF_MAX_UNREAD, DEFAULT_MAX_UNREAD),
        ): _num(5, 200),
        vol.Required(
            CONF_FOLDER, default=defaults.get(CONF_FOLDER, DEFAULT_FOLDER)
        ): _text(),
        vol.Required(
            CONF_NIGHT_PAUSE, default=bool(defaults.get(CONF_NIGHT_PAUSE, False))
        ): BooleanSelector(),
        vol.Required(
            CONF_KEEPALIVE_ENABLED,
            default=bool(defaults.get(CONF_KEEPALIVE_ENABLED, spec.supports_keepalive)),
        ): BooleanSelector(),
        vol.Required(
            CONF_KEEPALIVE_INTERVAL_DAYS,
            default=int(
                defaults.get(CONF_KEEPALIVE_INTERVAL_DAYS, spec.default_keepalive_days)
            ),
        ): _num(1, 300),
        vol.Required(
            CONF_KEEPALIVE_MONTHLY_TARGET_DAYS,
            default=int(
                defaults.get(
                    CONF_KEEPALIVE_MONTHLY_TARGET_DAYS,
                    spec.default_monthly_target_days,
                )
            ),
        ): _num(0, 28),
        vol.Required(
            CONF_KEEPALIVE_MAIL_ENABLED,
            default=bool(defaults.get(CONF_KEEPALIVE_MAIL_ENABLED, False)),
        ): BooleanSelector(),
        vol.Optional(
            CONF_KEEPALIVE_TARGET_EMAIL,
            default=str(defaults.get(CONF_KEEPALIVE_TARGET_EMAIL, "")),
        ): _text(TextSelectorType.EMAIL),
        vol.Required(
            CONF_KEEPALIVE_MAIL_INTERVAL_DAYS,
            default=int(
                defaults.get(
                    CONF_KEEPALIVE_MAIL_INTERVAL_DAYS,
                    spec.default_keepalive_mail_days,
                )
            ),
        ): _num(1, 300),
        vol.Required(
            CONF_KEEPALIVE_SUBJECT_PREFIX,
            default=str(
                defaults.get(CONF_KEEPALIVE_SUBJECT_PREFIX, spec.default_subject_prefix)
            ),
        ): _text(),
        vol.Optional(
            CONF_KEEPALIVE_BODY_TEMPLATE,
            default=str(defaults.get(CONF_KEEPALIVE_BODY_TEMPLATE, "")),
        ): _text(multiline=True),
        vol.Optional(
            CONF_MCP_ENABLED,
            default=bool(defaults.get(CONF_MCP_ENABLED, False)),
        ): BooleanSelector(),
        vol.Optional(
            CONF_MCP_API_TOKEN,
            default=str(defaults.get(CONF_MCP_API_TOKEN, "")),
        ): _text(TextSelectorType.PASSWORD),
        vol.Optional(
            CONF_MCP_READ_ONLY,
            default=bool(defaults.get(CONF_MCP_READ_ONLY, False)),
        ): BooleanSelector(),
    }
    return vol.Schema(schema)
