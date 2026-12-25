"""The GMX Mail Keepalive integration."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv

from .adb_client import GmxAdbClient
from .const import (
    ADB_KEY_FILENAME,
    ATTR_BODY,
    ATTR_ENTRY_ID,
    ATTR_SUBJECT,
    ATTR_TARGET_EMAIL,
    CONF_ADB_HOST,
    CONF_ADB_KEY_PATH,
    CONF_ADB_PORT,
    CONF_PACKAGE_NAME,
    DEFAULT_ADB_PORT,
    DEFAULT_PACKAGE_NAME,
    DOMAIN,
    PLATFORMS,
    SERVICE_RUN_ACTIVITY,
    SERVICE_SEND_MAIL,
)
from .coordinator import GmxKeepaliveCoordinator
from .ha_sentinel_discovery import async_register_with_ha_sentinel

type GmxKeepaliveConfigEntry = ConfigEntry[GmxKeepaliveCoordinator]

_SERVICE_RUN_ACTIVITY_SCHEMA = vol.Schema(
    {vol.Optional(ATTR_ENTRY_ID): cv.string}
)

_SERVICE_SEND_MAIL_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_ENTRY_ID): cv.string,
        vol.Optional(ATTR_TARGET_EMAIL): cv.string,
        vol.Optional(ATTR_SUBJECT): cv.string,
        vol.Optional(ATTR_BODY): cv.string,
    }
)


def _select_coordinators(
    hass: HomeAssistant, entry_id: str | None
) -> list[GmxKeepaliveCoordinator]:
    entries = hass.config_entries.async_entries(DOMAIN)
    coordinators: list[GmxKeepaliveCoordinator] = []
    for entry in entries:
        if entry_id and entry.entry_id != entry_id:
            continue
        runtime_data = getattr(entry, "runtime_data", None)
        if isinstance(runtime_data, GmxKeepaliveCoordinator):
            coordinators.append(runtime_data)
    return coordinators


def _async_register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, SERVICE_RUN_ACTIVITY):
        return

    async def _handle_run_activity(call: ServiceCall) -> None:
        entry_id = call.data.get(ATTR_ENTRY_ID)
        for coordinator in _select_coordinators(hass, entry_id):
            await coordinator.async_trigger_activity()

    async def _handle_send_mail(call: ServiceCall) -> None:
        entry_id = call.data.get(ATTR_ENTRY_ID)
        for coordinator in _select_coordinators(hass, entry_id):
            await coordinator.async_trigger_mail(
                target_email=call.data.get(ATTR_TARGET_EMAIL),
                subject=call.data.get(ATTR_SUBJECT),
                body=call.data.get(ATTR_BODY),
            )

    hass.services.async_register(
        DOMAIN,
        SERVICE_RUN_ACTIVITY,
        _handle_run_activity,
        schema=_SERVICE_RUN_ACTIVITY_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SEND_MAIL,
        _handle_send_mail,
        schema=_SERVICE_SEND_MAIL_SCHEMA,
    )


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_setup_entry(
    hass: HomeAssistant, entry: GmxKeepaliveConfigEntry
) -> bool:
    """Set up GMX Mail Keepalive from a config entry."""
    key_path = str(entry.data.get(CONF_ADB_KEY_PATH) or "").strip() or hass.config.path(
        ".storage", ADB_KEY_FILENAME
    )
    client = GmxAdbClient(
        hass,
        host=str(entry.data[CONF_ADB_HOST]),
        port=int(entry.data.get(CONF_ADB_PORT, DEFAULT_ADB_PORT)),
        package_name=str(entry.data.get(CONF_PACKAGE_NAME, DEFAULT_PACKAGE_NAME)),
        key_path=key_path,
    )
    coordinator = GmxKeepaliveCoordinator(hass, entry, client)
    await coordinator.async_load_state()
    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _async_register_services(hass)

    entry.async_create_background_task(
        hass,
        async_register_with_ha_sentinel(hass, entry),
        name=f"{DOMAIN}_ha_sentinel_discovery",
    )
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: GmxKeepaliveConfigEntry
) -> bool:
    """Unload a GMX Mail Keepalive config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        remaining = [
            e
            for e in hass.config_entries.async_entries(DOMAIN)
            if e.entry_id != entry.entry_id
        ]
        if not remaining:
            if hass.services.has_service(DOMAIN, SERVICE_RUN_ACTIVITY):
                hass.services.async_remove(DOMAIN, SERVICE_RUN_ACTIVITY)
            if hass.services.has_service(DOMAIN, SERVICE_SEND_MAIL):
                hass.services.async_remove(DOMAIN, SERVICE_SEND_MAIL)
    return unload_ok
