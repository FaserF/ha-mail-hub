"""WebSocket API for the Mail Hub sidebar panel and standalone PWA."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant

from .exceptions import MailHubError
from .hub import get_hub


def async_register_ws_commands(hass: HomeAssistant) -> None:
    """Register all Mail Hub WebSocket commands once."""
    websocket_api.async_register_command(hass, ws_list_accounts)
    websocket_api.async_register_command(hass, ws_list_unread)
    websocket_api.async_register_command(hass, ws_get_message)
    websocket_api.async_register_command(hass, ws_mark_read)
    websocket_api.async_register_command(hass, ws_delete_message)
    websocket_api.async_register_command(hass, ws_search_messages)
    websocket_api.async_register_command(hass, ws_sync_now)
    websocket_api.async_register_command(hass, ws_run_keepalive)


@websocket_api.websocket_command({vol.Required("type"): "mail_hub/accounts"})
@websocket_api.async_response
async def ws_list_accounts(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    connection.send_result(msg["id"], {"accounts": get_hub(hass).list_accounts()})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "mail_hub/unread",
        vol.Optional("account_id"): str,
        vol.Optional("search", default=""): str,
        vol.Optional("preset", default=""): str,
        vol.Optional("limit", default=100): int,
    }
)
@websocket_api.async_response
async def ws_list_unread(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    try:
        items = get_hub(hass).list_unread(
            account_id=msg.get("account_id"),
            search=msg["search"],
            preset=msg["preset"],
            limit=msg["limit"],
        )
        connection.send_result(msg["id"], {"messages": items})
    except MailHubError as err:
        connection.send_error(msg["id"], "mail_hub_error", str(err))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "mail_hub/message",
        vol.Required("account_id"): str,
        vol.Required("uid"): str,
    }
)
@websocket_api.async_response
async def ws_get_message(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    try:
        detail = await get_hub(hass).async_get_message(msg["account_id"], msg["uid"])
        connection.send_result(msg["id"], detail)
    except MailHubError as err:
        connection.send_error(msg["id"], "mail_hub_error", str(err))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "mail_hub/mark_read",
        vol.Required("account_id"): str,
        vol.Required("uid"): str,
        vol.Optional("is_read", default=True): bool,
    }
)
@websocket_api.async_response
async def ws_mark_read(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    try:
        ok = await get_hub(hass).async_mark_read(
            msg["account_id"], msg["uid"], is_read=msg["is_read"]
        )
        connection.send_result(msg["id"], {"ok": ok})
    except MailHubError as err:
        connection.send_error(msg["id"], "mail_hub_error", str(err))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "mail_hub/delete",
        vol.Required("account_id"): str,
        vol.Required("uid"): str,
    }
)
@websocket_api.async_response
async def ws_delete_message(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    try:
        ok = await get_hub(hass).async_delete_message(msg["account_id"], msg["uid"])
        connection.send_result(msg["id"], {"ok": ok})
    except MailHubError as err:
        connection.send_error(msg["id"], "mail_hub_error", str(err))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "mail_hub/search",
        vol.Optional("account_id"): str,
        vol.Optional("query", default=""): str,
        vol.Optional("preset", default=""): str,
        vol.Optional("since_days", default=30): int,
        vol.Optional("limit", default=50): int,
    }
)
@websocket_api.async_response
async def ws_search_messages(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    try:
        items = await get_hub(hass).async_search_messages(
            account_id=msg.get("account_id"),
            query=msg["query"],
            preset=msg["preset"],
            since_days=msg["since_days"],
            limit=msg["limit"],
        )
        connection.send_result(msg["id"], {"messages": items})
    except MailHubError as err:
        connection.send_error(msg["id"], "mail_hub_error", str(err))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "mail_hub/sync",
        vol.Optional("account_id"): str,
    }
)
@websocket_api.async_response
async def ws_sync_now(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    hub = get_hub(hass)
    coords = (
        [hub.get_coordinator(msg["account_id"])]
        if msg.get("account_id")
        else hub.all_coordinators()
    )
    for coord in coords:
        await coord.async_refresh()
    connection.send_result(msg["id"], {"ok": True, "synced": len(coords)})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "mail_hub/keepalive",
        vol.Required("account_id"): str,
        vol.Optional("send_mail"): bool,
    }
)
@websocket_api.async_response
async def ws_run_keepalive(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    try:
        coord = get_hub(hass).get_coordinator(msg["account_id"])
        st = await coord.async_run_keepalive(send_mail=msg.get("send_mail"))
        connection.send_result(msg["id"], {"ok": True, "status": st.status})
    except MailHubError as err:
        connection.send_error(msg["id"], "mail_hub_error", str(err))
