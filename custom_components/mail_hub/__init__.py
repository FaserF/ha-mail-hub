"""The Mail Hub integration (multi-provider unread inbox, keepalive, PWA & MCP)."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.components import frontend
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers import config_validation as cv

from .const import (
    CONF_PROVIDER,
    DOMAIN,
    PANEL_ICON,
    PANEL_JS_URL,
    PANEL_TITLE,
    PANEL_URL_PATH,
    PLATFORMS,
    SERVICE_DELETE_MESSAGE,
    SERVICE_GET_MESSAGE,
    SERVICE_LIST_UNREAD,
    SERVICE_MARK_READ,
    SERVICE_RUN_KEEPALIVE,
    SERVICE_SEARCH_MESSAGES,
    SERVICE_SEND_MAIL,
    SERVICE_SYNC_NOW,
)
from .coordinator import MailAccountCoordinator
from .ha_sentinel_discovery import async_register_with_ha_sentinel
from .hub import get_hub
from .mcp_server import async_setup_mcp_server
from .pii_migration import async_sanitize_entry_and_registry
from .providers.base import build_provider, get_provider_spec
from .standalone_pwa import async_register_http_views
from .ws_api import async_register_ws_commands

_LOGGER = logging.getLogger(__name__)
type MailHubConfigEntry = ConfigEntry[MailAccountCoordinator]

_PANEL_REGISTERED_KEY = "_mail_hub_panel_registered"
_SERVICES_REGISTERED_KEY = "_mail_hub_services_registered"


def _async_register_services(hass: HomeAssistant) -> None:
    bucket: dict[str, Any] = hass.data.setdefault(DOMAIN, {})
    if bucket.get(_SERVICES_REGISTERED_KEY):
        return

    async def _list_unread(call: ServiceCall) -> dict[str, Any]:
        items = get_hub(hass).list_unread(
            account_id=call.data.get("account_id"),
            search=call.data.get("search", ""),
            preset=call.data.get("preset", ""),
            limit=call.data.get("limit", 50),
        )
        return {"count": len(items), "messages": items}

    async def _get_message(call: ServiceCall) -> dict[str, Any]:
        return await get_hub(hass).async_get_message(
            call.data["account_id"], call.data["uid"]
        )

    async def _mark_read(call: ServiceCall) -> None:
        await get_hub(hass).async_mark_read(
            call.data["account_id"],
            call.data["uid"],
            is_read=call.data.get("is_read", True),
        )

    async def _delete_message(call: ServiceCall) -> None:
        await get_hub(hass).async_delete_message(
            call.data["account_id"], call.data["uid"]
        )

    async def _search_messages(call: ServiceCall) -> dict[str, Any]:
        items = await get_hub(hass).async_search_messages(
            account_id=call.data.get("account_id"),
            query=call.data.get("query", ""),
            preset=call.data.get("preset", ""),
            since_days=call.data.get("since_days", 30),
            limit=call.data.get("limit", 50),
        )
        return {"count": len(items), "messages": items}

    async def _sync_now(call: ServiceCall) -> None:
        hub = get_hub(hass)
        account_id = call.data.get("account_id")
        coords = (
            [hub.get_coordinator(account_id)] if account_id else hub.all_coordinators()
        )
        for coord in coords:
            await coord.async_refresh()

    async def _run_keepalive(call: ServiceCall) -> None:
        coord = get_hub(hass).get_coordinator(call.data["account_id"])
        await coord.async_run_keepalive(
            send_mail=call.data.get("send_mail"), bypass_cooldown=True
        )

    async def _send_mail(call: ServiceCall) -> None:
        coord = get_hub(hass).get_coordinator(call.data["account_id"])
        await coord.provider.async_send_mail(
            target_email=call.data["target_email"],
            subject=call.data["subject"],
            body=call.data["body"],
        )

    hass.services.async_register(
        DOMAIN,
        SERVICE_LIST_UNREAD,
        _list_unread,
        schema=vol.Schema(
            {
                vol.Optional("account_id"): cv.string,
                vol.Optional("search", default=""): cv.string,
                vol.Optional("preset", default=""): cv.string,
                vol.Optional("limit", default=50): vol.Coerce(int),
            }
        ),
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_MESSAGE,
        _get_message,
        schema=vol.Schema(
            {vol.Required("account_id"): cv.string, vol.Required("uid"): cv.string}
        ),
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_MARK_READ,
        _mark_read,
        schema=vol.Schema(
            {
                vol.Required("account_id"): cv.string,
                vol.Required("uid"): cv.string,
                vol.Optional("is_read", default=True): cv.boolean,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_DELETE_MESSAGE,
        _delete_message,
        schema=vol.Schema(
            {vol.Required("account_id"): cv.string, vol.Required("uid"): cv.string}
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SEARCH_MESSAGES,
        _search_messages,
        schema=vol.Schema(
            {
                vol.Optional("account_id"): cv.string,
                vol.Optional("query", default=""): cv.string,
                vol.Optional("preset", default=""): cv.string,
                vol.Optional("since_days", default=30): vol.Coerce(int),
                vol.Optional("limit", default=50): vol.Coerce(int),
            }
        ),
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SYNC_NOW,
        _sync_now,
        schema=vol.Schema({vol.Optional("account_id"): cv.string}),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RUN_KEEPALIVE,
        _run_keepalive,
        schema=vol.Schema(
            {
                vol.Required("account_id"): cv.string,
                vol.Optional("send_mail"): cv.boolean,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SEND_MAIL,
        _send_mail,
        schema=vol.Schema(
            {
                vol.Required("account_id"): cv.string,
                vol.Required("target_email"): cv.string,
                vol.Required("subject"): cv.string,
                vol.Required("body"): cv.string,
            }
        ),
    )
    bucket[_SERVICES_REGISTERED_KEY] = True


def _async_register_panel(hass: HomeAssistant) -> None:
    bucket: dict[str, Any] = hass.data.setdefault(DOMAIN, {})
    if bucket.get(_PANEL_REGISTERED_KEY) or not hasattr(hass, "http"):
        return
    try:
        frontend.async_register_built_in_panel(
            hass,
            component_name="custom",
            sidebar_title=PANEL_TITLE,
            sidebar_icon=PANEL_ICON,
            frontend_url_path=PANEL_URL_PATH,
            config={
                "_panel_custom": {
                    "name": "mail-hub-panel",
                    "module_url": PANEL_JS_URL,
                }
            },
            require_admin=False,
        )
        bucket[_PANEL_REGISTERED_KEY] = True
    except Exception:
        _LOGGER.debug("Skipping Mail Hub panel registration in minimal HA runtime")


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_setup_entry(hass: HomeAssistant, entry: MailHubConfigEntry) -> bool:
    """Set up one Mail Hub account entry."""
    spec = get_provider_spec(entry.data.get(CONF_PROVIDER))
    await async_sanitize_entry_and_registry(hass, entry, spec.label)
    oauth_session = None
    if spec.auth_mode == "oauth2":
        impl = await config_entry_oauth2_flow.async_get_config_entry_implementation(
            hass, entry
        )
        oauth_session = config_entry_oauth2_flow.OAuth2Session(hass, entry, impl)

    provider = build_provider(
        hass, entry_id=entry.entry_id, data=entry.data, oauth_session=oauth_session
    )
    coordinator = MailAccountCoordinator(hass, entry, provider)
    await coordinator.async_load_state()
    entry.runtime_data = coordinator
    get_hub(hass).register(entry.entry_id, coordinator)

    async_register_http_views(hass)
    async_register_ws_commands(hass)
    async_setup_mcp_server(hass)
    _async_register_services(hass)
    _async_register_panel(hass)

    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    entry.async_create_background_task(
        hass,
        async_register_with_ha_sentinel(hass, entry),
        name=f"{DOMAIN}_ha_sentinel_discovery",
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MailHubConfigEntry) -> bool:
    """Unload one Mail Hub account entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        get_hub(hass).unregister(entry.entry_id)
        remaining = [
            e
            for e in hass.config_entries.async_entries(DOMAIN)
            if e.entry_id != entry.entry_id
        ]
        if not remaining:
            bucket: dict[str, Any] = hass.data.get(DOMAIN, {})
            for svc in (
                SERVICE_LIST_UNREAD,
                SERVICE_GET_MESSAGE,
                SERVICE_MARK_READ,
                SERVICE_DELETE_MESSAGE,
                SERVICE_SEARCH_MESSAGES,
                SERVICE_SYNC_NOW,
                SERVICE_RUN_KEEPALIVE,
                SERVICE_SEND_MAIL,
            ):
                if hass.services.has_service(DOMAIN, svc):
                    hass.services.async_remove(DOMAIN, svc)
            bucket[_SERVICES_REGISTERED_KEY] = False
    return unload_ok
