"""The GMX Mail Keepalive integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .ha_sentinel_discovery import async_register_with_ha_sentinel


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up integration from a config entry."""
    entry.async_create_background_task(
        hass,
        async_register_with_ha_sentinel(hass, entry),
        name=f"{DOMAIN}_ha_sentinel_discovery",
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    return True
