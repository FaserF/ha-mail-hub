"""MCP tool registrations for Mail Hub (consumed by MCPHub and Hermes)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .const import SEARCH_PRESETS
from .hub import get_hub
from .mcp_core import McpServerCore, McpToolSpec

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


def register_mail_hub_tools(core: McpServerCore, hass: HomeAssistant) -> None:
    """Register unified Mail Hub read and write MCP tools."""

    async def _list_accounts(_args: dict[str, Any]) -> dict[str, Any]:
        accounts = get_hub(hass).list_accounts()
        return {"count": len(accounts), "accounts": accounts}

    async def _list_unread(args: dict[str, Any]) -> dict[str, Any]:
        items = get_hub(hass).list_unread(
            account_id=args.get("account_id") or None,
            search=str(args.get("search") or ""),
            preset=str(args.get("preset") or ""),
            limit=int(args.get("limit") or 50),
        )
        return {"count": len(items), "messages": items}

    async def _get_message(args: dict[str, Any]) -> dict[str, Any]:
        return await get_hub(hass).async_get_message(
            str(args["account_id"]), str(args["uid"])
        )

    async def _search_messages(args: dict[str, Any]) -> dict[str, Any]:
        items = await get_hub(hass).async_search_messages(
            account_id=args.get("account_id") or None,
            query=str(args.get("query") or ""),
            preset=str(args.get("preset") or ""),
            since_days=int(args.get("since_days") or 30),
            limit=int(args.get("limit") or 50),
        )
        return {
            "count": len(items),
            "preset": str(args.get("preset") or ""),
            "available_presets": sorted(SEARCH_PRESETS),
            "messages": items,
        }

    async def _mark_read(args: dict[str, Any]) -> dict[str, Any]:
        ok = await get_hub(hass).async_mark_read(
            str(args["account_id"]),
            str(args["uid"]),
            is_read=bool(args.get("is_read", True)),
        )
        return {"ok": ok, "account_id": args["account_id"], "uid": args["uid"]}

    async def _delete_message(args: dict[str, Any]) -> dict[str, Any]:
        ok = await get_hub(hass).async_delete_message(
            str(args["account_id"]), str(args["uid"])
        )
        return {"ok": ok, "account_id": args["account_id"], "uid": args["uid"]}

    async def _sync_now(args: dict[str, Any]) -> dict[str, Any]:
        hub = get_hub(hass)
        account_id = args.get("account_id")
        coords = (
            [hub.get_coordinator(str(account_id))]
            if account_id
            else hub.all_coordinators()
        )
        for coord in coords:
            await coord.async_refresh()
        return {"ok": True, "synced_accounts": len(coords)}

    async def _run_keepalive(args: dict[str, Any]) -> dict[str, Any]:
        coord = get_hub(hass).get_coordinator(str(args["account_id"]))
        state = await coord.async_run_keepalive(
            send_mail=args.get("send_mail"), bypass_cooldown=True
        )
        return {
            "ok": True,
            "status": state.status,
            "active_days_this_month": state.keepalive.active_days_this_month,
        }

    async def _send_mail(args: dict[str, Any]) -> dict[str, Any]:
        coord = get_hub(hass).get_coordinator(str(args["account_id"]))
        res = await coord.provider.async_send_mail(
            target_email=str(args["target_email"]),
            subject=str(args["subject"]),
            body=str(args["body"]),
        )
        return {
            "ok": True,
            "target_email": res.target_email,
            "subject": res.subject,
            "timestamp": res.timestamp.isoformat(),
        }

    specs = (
        McpToolSpec(
            name="mail_hub_list_accounts",
            description="List all configured Mail Hub accounts (Gmail, Yahoo, GMX, OK.de, Exchange Online) with unread counts and keepalive status.",
            input_schema={"type": "object", "properties": {}},
            handler=_list_accounts,
            read_only=True,
            category="mail",
        ),
        McpToolSpec(
            name="mail_hub_list_unread",
            description="List cached unread email summaries across all accounts or filtered by account_id, search query, or preset (invoices, orders, receipts, subscriptions).",
            input_schema={
                "type": "object",
                "properties": {
                    "account_id": {"type": "string"},
                    "search": {"type": "string"},
                    "preset": {"type": "string", "enum": sorted(SEARCH_PRESETS)},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 200},
                },
            },
            handler=_list_unread,
            read_only=True,
            category="mail",
        ),
        McpToolSpec(
            name="mail_hub_get_message",
            description="Fetch full email body (plain text and sanitized HTML) for a specific account_id and uid.",
            input_schema={
                "type": "object",
                "properties": {
                    "account_id": {"type": "string"},
                    "uid": {"type": "string"},
                },
                "required": ["account_id", "uid"],
            },
            handler=_get_message,
            read_only=True,
            category="mail",
        ),
        McpToolSpec(
            name="mail_hub_search_messages",
            description="Live-search emails across all configured Mail Hub accounts (supports presets: invoices, orders, receipts, subscriptions).",
            input_schema={
                "type": "object",
                "properties": {
                    "account_id": {"type": "string"},
                    "query": {"type": "string"},
                    "preset": {"type": "string", "enum": sorted(SEARCH_PRESETS)},
                    "since_days": {"type": "integer", "minimum": 1, "maximum": 365},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 200},
                },
            },
            handler=_search_messages,
            read_only=True,
            category="mail",
        ),
        McpToolSpec(
            name="mail_hub_mark_read",
            description="Mark a message as read or unread.",
            input_schema={
                "type": "object",
                "properties": {
                    "account_id": {"type": "string"},
                    "uid": {"type": "string"},
                    "is_read": {"type": "boolean"},
                },
                "required": ["account_id", "uid"],
            },
            handler=_mark_read,
            read_only=False,
            category="mail",
        ),
        McpToolSpec(
            name="mail_hub_delete_message",
            description="Delete or move a message to trash.",
            input_schema={
                "type": "object",
                "properties": {
                    "account_id": {"type": "string"},
                    "uid": {"type": "string"},
                },
                "required": ["account_id", "uid"],
            },
            handler=_delete_message,
            read_only=False,
            category="mail",
        ),
        McpToolSpec(
            name="mail_hub_sync_now",
            description="Immediately sync unread emails across all accounts or one account_id.",
            input_schema={
                "type": "object",
                "properties": {"account_id": {"type": "string"}},
            },
            handler=_sync_now,
            read_only=False,
            category="mail",
        ),
        McpToolSpec(
            name="mail_hub_run_keepalive",
            description="Trigger keepalive activity (GMX Android App via ADB or OK.de IMAP check) for one account_id.",
            input_schema={
                "type": "object",
                "properties": {
                    "account_id": {"type": "string"},
                    "send_mail": {"type": "boolean"},
                },
                "required": ["account_id"],
            },
            handler=_run_keepalive,
            read_only=False,
            category="keepalive",
        ),
        McpToolSpec(
            name="mail_hub_send_mail",
            description="Send a short plain-text email through the specified account_id.",
            input_schema={
                "type": "object",
                "properties": {
                    "account_id": {"type": "string"},
                    "target_email": {"type": "string"},
                    "subject": {"type": "string"},
                    "body": {"type": "string"},
                },
                "required": ["account_id", "target_email", "subject", "body"],
            },
            handler=_send_mail,
            read_only=False,
            category="mail",
        ),
    )
    for spec in specs:
        core.register_tool(spec)
