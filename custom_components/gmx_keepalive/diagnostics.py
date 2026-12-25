"""Diagnostics support for GMX Mail Keepalive."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_ADB_HOST, CONF_ADB_KEY_PATH, CONF_TARGET_EMAIL
from .coordinator import GmxKeepaliveCoordinator

TO_REDACT: set[str] = {CONF_ADB_HOST, CONF_TARGET_EMAIL, CONF_ADB_KEY_PATH}
ISSUE_KEYS_TO_REDACT: set[str] = {CONF_ADB_HOST, CONF_TARGET_EMAIL}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return redacted diagnostics for a config entry."""
    coordinator: GmxKeepaliveCoordinator = entry.runtime_data
    return {
        "entry": {
            "entry_id": entry.entry_id,
            "title": entry.title,
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "state": coordinator.state.to_dict(),
    }
