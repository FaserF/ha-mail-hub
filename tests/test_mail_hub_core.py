"""Tests for Mail Hub config flow, options flow, coordinator, MCP, WS, and services."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.mail_hub.const import (
    CONF_ACCOUNT_LABEL,
    CONF_FOLDER,
    CONF_IMAP_HOST,
    CONF_IMAP_PORT,
    CONF_KEEPALIVE_BODY_TEMPLATE,
    CONF_KEEPALIVE_ENABLED,
    CONF_KEEPALIVE_INTERVAL_DAYS,
    CONF_KEEPALIVE_MAIL_ENABLED,
    CONF_KEEPALIVE_MAIL_INTERVAL_DAYS,
    CONF_KEEPALIVE_MONTHLY_TARGET_DAYS,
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
    DOMAIN,
    PROVIDER_GMX,
    PROVIDER_OK_DE,
    SERVICE_LIST_UNREAD,
    SERVICE_SEARCH_MESSAGES,
    STATUS_KEEPALIVE_OK,
)
from custom_components.mail_hub.diagnostics import (
    ISSUE_KEYS_TO_REDACT,
    TO_REDACT,
    async_get_config_entry_diagnostics,
)
from custom_components.mail_hub.exceptions import MailAuthError
from custom_components.mail_hub.mcp_server import build_mail_hub_mcp_core
from custom_components.mail_hub.models import (
    ActivityResult,
    MailMessageDetail,
    MailMessageSummary,
)

IMAP_INPUT = {
    CONF_ACCOUNT_LABEL: "OK.de Main",
    CONF_USERNAME: "user@ok.de",
    CONF_PASSWORD: "secret",
    CONF_IMAP_HOST: "imap.ok.de",
    CONF_IMAP_PORT: 993,
    CONF_SMTP_HOST: "smtp.ok.de",
    CONF_SMTP_PORT: 587,
    CONF_FOLDER: "INBOX",
    CONF_SCAN_INTERVAL_MINUTES: 10,
    CONF_KEEPALIVE_ENABLED: True,
}


async def test_config_flow_and_options(hass: HomeAssistant) -> None:
    step1 = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert step1["type"] is FlowResultType.FORM

    step2 = await hass.config_entries.flow.async_configure(
        step1["flow_id"], {CONF_PROVIDER: PROVIDER_OK_DE}
    )
    assert step2["step_id"] == "imap"

    with patch(
        "custom_components.mail_hub.providers.imap_provider.ImapMailProvider.async_test_connection",
        new=AsyncMock(side_effect=MailAuthError("bad")),
    ):
        err_res = await hass.config_entries.flow.async_configure(
            step2["flow_id"], IMAP_INPUT
        )
    assert err_res["errors"]["base"] == "invalid_auth"

    with (
        patch(
            "custom_components.mail_hub.providers.imap_provider.ImapMailProvider.async_test_connection",
            new=AsyncMock(return_value=True),
        ),
        patch("custom_components.mail_hub.async_setup_entry", return_value=True),
    ):
        done = await hass.config_entries.flow.async_configure(
            step2["flow_id"], IMAP_INPUT
        )
        await hass.async_block_till_done()
    assert done["type"] is FlowResultType.CREATE_ENTRY
    entry_id = done["result"].entry_id

    opt = await hass.config_entries.options.async_init(entry_id)
    opt_done = await hass.config_entries.options.async_configure(
        opt["flow_id"],
        {
            CONF_SCAN_INTERVAL_MINUTES: 15,
            CONF_MAX_UNREAD: 40,
            CONF_FOLDER: "INBOX",
            CONF_NIGHT_PAUSE: False,
            CONF_KEEPALIVE_ENABLED: True,
            CONF_KEEPALIVE_INTERVAL_DAYS: 60,
            CONF_KEEPALIVE_MONTHLY_TARGET_DAYS: 0,
            CONF_KEEPALIVE_MAIL_ENABLED: True,
            CONF_KEEPALIVE_TARGET_EMAIL: "target@example.org",
            CONF_KEEPALIVE_MAIL_INTERVAL_DAYS: 90,
            CONF_KEEPALIVE_SUBJECT_PREFIX: "OK.de Keepalive",
            CONF_KEEPALIVE_BODY_TEMPLATE: "",
            CONF_MCP_ENABLED: True,
            CONF_MCP_API_TOKEN: "",
            CONF_MCP_READ_ONLY: False,
        },
    )
    assert opt_done["type"] is FlowResultType.CREATE_ENTRY
    assert opt_done["data"][CONF_MCP_API_TOKEN]  # auto-generated token


async def test_hub_entities_services_mcp_and_diagnostics(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="GMX Main",
        unique_id="gmx:user@gmx.de",
        data={
            **IMAP_INPUT,
            CONF_PROVIDER: PROVIDER_GMX,
            CONF_ACCOUNT_LABEL: "GMX Main",
            CONF_USERNAME: "user@gmx.de",
            CONF_IMAP_HOST: "imap.gmx.net",
            CONF_SMTP_HOST: "mail.gmx.net",
        },
        options={CONF_MCP_ENABLED: True, CONF_MCP_API_TOKEN: "tok-123"},
    )
    entry.add_to_hass(hass)

    msg = MailMessageSummary(
        uid="1",
        account_id=entry.entry_id,
        account_label="GMX Main",
        provider=PROVIDER_GMX,
        subject="Rechnung 12345",
        sender="billing@example.org",
        date="2026-12-25T10:00:00Z",
        snippet="49,99 EUR",
        category_hints=["invoices"],
        amount_hint="49,99 EUR",
    )
    detail = MailMessageDetail(
        uid="1",
        account_id=entry.entry_id,
        account_label="GMX Main",
        provider=PROVIDER_GMX,
        subject="Rechnung 12345",
        sender="billing@example.org",
        date="2026-12-25T10:00:00Z",
        body_text="49,99 EUR",
    )
    now = datetime.now(UTC)

    with (
        patch(
            "custom_components.mail_hub.providers.imap_provider.ImapMailProvider.async_fetch_unread",
            new=AsyncMock(return_value=[msg]),
        ),
        patch(
            "custom_components.mail_hub.providers.imap_provider.ImapMailProvider.async_get_message",
            new=AsyncMock(return_value=detail),
        ),
        patch(
            "custom_components.mail_hub.providers.imap_provider.ImapMailProvider.async_search_messages",
            new=AsyncMock(return_value=[msg]),
        ),
        patch(
            "custom_components.mail_hub.providers.imap_provider.ImapMailProvider.async_mark_read",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "custom_components.mail_hub.providers.imap_provider.ImapMailProvider.async_run_keepalive",
            new=AsyncMock(return_value=ActivityResult(timestamp=now)),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        await hass.services.async_call(
            "button",
            "press",
            {"entity_id": "button.gmx_main_sync_now"},
            blocking=True,
        )
        assert hass.states.get("sensor.gmx_main_unread_emails").state == "1"
        assert (
            hass.states.get("binary_sensor.gmx_main_authentication_required").state
            == "off"
        )

        resp_unread = await hass.services.async_call(
            DOMAIN,
            SERVICE_LIST_UNREAD,
            {"preset": "invoices"},
            blocking=True,
            return_response=True,
        )
        assert resp_unread["count"] == 1

        resp_search = await hass.services.async_call(
            DOMAIN,
            SERVICE_SEARCH_MESSAGES,
            {"preset": "invoices", "since_days": 30},
            blocking=True,
            return_response=True,
        )
        assert resp_search["messages"][0]["amount_hint"] == "49,99 EUR"

        # Test native MCP tools directly via McpServerCore
        core = build_mail_hub_mcp_core(hass)
        tools_res = await core.handle_jsonrpc(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        )
        tool_names = {t["name"] for t in tools_res["result"]["tools"]}
        assert "mail_hub_list_accounts" in tool_names
        assert "mail_hub_search_messages" in tool_names
        assert "mail_hub_mark_read" in tool_names

        call_res = await core.handle_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "mail_hub_get_message",
                    "arguments": {"account_id": entry.entry_id, "uid": "1"},
                },
            }
        )
        assert not call_res["result"]["isError"]

        # Trigger keepalive button
        await hass.services.async_call(
            "button",
            "press",
            {"entity_id": "button.gmx_main_run_keepalive"},
            blocking=True,
        )
        assert hass.states.get("sensor.gmx_main_status").state == STATUS_KEEPALIVE_OK

    # Diagnostics redaction
    assert CONF_PASSWORD in TO_REDACT
    assert CONF_MCP_API_TOKEN in TO_REDACT
    assert CONF_MCP_API_TOKEN in ISSUE_KEYS_TO_REDACT
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["entry"]["data"][CONF_PASSWORD] == "**REDACTED**"
    assert diag["entry"]["options"][CONF_MCP_API_TOKEN] == "**REDACTED**"

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert not hass.services.has_service(DOMAIN, SERVICE_SEARCH_MESSAGES)
