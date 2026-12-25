"""Diagnostics support for Mail Hub."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import (
    CONF_KEEPALIVE_ADB_HOST,
    CONF_KEEPALIVE_ADB_KEY_PATH,
    CONF_KEEPALIVE_TARGET_EMAIL,
    CONF_MCP_API_TOKEN,
    CONF_PASSWORD,
    CONF_USERNAME,
)
from .coordinator import MailAccountCoordinator

TO_REDACT: set[str] = {
    CONF_USERNAME,
    CONF_PASSWORD,
    CONF_KEEPALIVE_ADB_HOST,
    CONF_KEEPALIVE_ADB_KEY_PATH,
    CONF_KEEPALIVE_TARGET_EMAIL,
    CONF_MCP_API_TOKEN,
    "token",
    "access_token",
    "refresh_token",
}
ISSUE_KEYS_TO_REDACT: set[str] = {
    CONF_USERNAME,
    CONF_PASSWORD,
    CONF_KEEPALIVE_ADB_HOST,
    CONF_KEEPALIVE_TARGET_EMAIL,
    CONF_MCP_API_TOKEN,
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    coordinator: MailAccountCoordinator = entry.runtime_data
    return {
        "entry": {
            "entry_id": entry.entry_id,
            "title": entry.title,
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "state": {
            "status": coordinator.state.status,
            "unread_count": coordinator.state.unread_count,
            "auth_required": coordinator.state.auth_required,
            "keepalive": coordinator.state.keepalive.to_dict(),
        },
    }
