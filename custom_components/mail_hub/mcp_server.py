"""Opt-in Streamable HTTP MCP endpoint for Mail Hub (/api/mail_hub/mcp)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .const import (
    CONF_MCP_API_TOKEN,
    CONF_MCP_ENABLED,
    CONF_MCP_READ_ONLY,
    DOMAIN,
)
from .mcp_core import McpServerCore
from .mcp_server_base import HaMcpConfig, async_register_ha_mcp_view
from .mcp_tools import register_mail_hub_tools

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


def _merged_mcp_opts(hass: HomeAssistant) -> dict[str, Any]:
    for entry in hass.config_entries.async_entries(DOMAIN):
        merged = {**entry.data, **entry.options}
        if merged.get(CONF_MCP_ENABLED):
            return merged
    return {}


def _resolve_mcp_config(hass: HomeAssistant) -> HaMcpConfig:
    opts = _merged_mcp_opts(hass)
    if not opts:
        return HaMcpConfig(enabled=False, api_token="", read_only=False)
    return HaMcpConfig(
        enabled=True,
        api_token=str(opts.get(CONF_MCP_API_TOKEN) or "").strip(),
        read_only=bool(opts.get(CONF_MCP_READ_ONLY, False)),
    )


def build_mail_hub_mcp_core(hass: HomeAssistant) -> McpServerCore:
    """Build the unified Mail Hub McpServerCore instance."""
    core = McpServerCore(
        server_name="mail-hub",
        server_version="0.2.0",
        instructions=(
            "Mail Hub MCP server: unified unread inbox across Gmail (IMAP & OAuth2), "
            "Yahoo, GMX (with optional ADB keepalive), OK.de, Exchange Online (Graph API), "
            "message search (invoices/orders/receipts/subscriptions), mark read, delete, and send."
        ),
    )
    register_mail_hub_tools(core, hass)
    return core


def async_setup_mcp_server(hass: HomeAssistant) -> None:
    """Idempotently register the opt-in /api/mail_hub/mcp Streamable HTTP view."""
    if not hasattr(hass, "http"):
        return
    core = build_mail_hub_mcp_core(hass)
    async_register_ha_mcp_view(hass, DOMAIN, core, lambda: _resolve_mcp_config(hass))
