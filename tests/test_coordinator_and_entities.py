"""Tests for coordinator, entities, persistence, repairs, services, and diagnostics."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.gmx_keepalive.const import (
    ATTR_BODY,
    ATTR_ENTRY_ID,
    ATTR_SUBJECT,
    ATTR_TARGET_EMAIL,
    CONF_ACCOUNT_LABEL,
    CONF_ACTIVITY_INTERVAL_DAYS,
    CONF_ADB_HOST,
    CONF_ADB_PORT,
    CONF_MAIL_ENABLED,
    CONF_MAIL_INTERVAL_DAYS,
    CONF_MONTHLY_TARGET_DAYS,
    CONF_NIGHT_PAUSE,
    CONF_PACKAGE_NAME,
    CONF_TARGET_EMAIL,
    DEFAULT_PACKAGE_NAME,
    DOMAIN,
    ISSUE_LOGIN_REQUIRED_PREFIX,
    SERVICE_RUN_ACTIVITY,
    SERVICE_SEND_MAIL,
    STATUS_ADB_ERROR,
    STATUS_IDLE,
    STATUS_LOGIN_REQUIRED,
    STATUS_OK,
)
from custom_components.gmx_keepalive.coordinator import is_night_quiet_window
from custom_components.gmx_keepalive.diagnostics import (
    ISSUE_KEYS_TO_REDACT,
    TO_REDACT,
    async_get_config_entry_diagnostics,
)
from custom_components.gmx_keepalive.exceptions import (
    GmxAdbConnectionError,
    GmxLoginRequiredError,
)
from custom_components.gmx_keepalive.models import ActivityResult, MailSendResult


def _create_entry(hass: HomeAssistant, *, night_pause: bool = False) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="GMX Main",
        unique_id="android.example.invalid:5555:gmx main",
        data={
            CONF_ACCOUNT_LABEL: "GMX Main",
            CONF_ADB_HOST: "android.example.invalid",
            CONF_ADB_PORT: 5555,
            CONF_PACKAGE_NAME: DEFAULT_PACKAGE_NAME,
            CONF_MAIL_ENABLED: True,
            CONF_TARGET_EMAIL: "target@example.org",
            CONF_ACTIVITY_INTERVAL_DAYS: 2,
            CONF_MAIL_INTERVAL_DAYS: 30,
            CONF_NIGHT_PAUSE: night_pause,
        },
        options={CONF_MONTHLY_TARGET_DAYS: 12},
    )
    entry.add_to_hass(hass)
    return entry


def test_is_night_quiet_window() -> None:
    assert is_night_quiet_window(datetime(2026, 12, 25, 23, 0, tzinfo=UTC)) is True
    assert is_night_quiet_window(datetime(2026, 12, 25, 5, 59, tzinfo=UTC)) is True
    assert is_night_quiet_window(datetime(2026, 12, 25, 6, 0, tzinfo=UTC)) is False
    assert is_night_quiet_window(datetime(2026, 12, 25, 14, 0, tzinfo=UTC)) is False


async def test_setup_entities_run_now_and_persistence(hass: HomeAssistant) -> None:
    entry = _create_entry(hass)
    now = datetime.now(UTC)

    with (
        patch(
            "custom_components.gmx_keepalive.adb_client.GmxAdbClient.async_run_activity",
            new=AsyncMock(return_value=ActivityResult(timestamp=now)),
        ) as mock_act,
        patch(
            "custom_components.gmx_keepalive.adb_client.GmxAdbClient.async_send_keepalive_mail",
            new=AsyncMock(
                return_value=MailSendResult(
                    timestamp=now,
                    target_email="target@example.org",
                    subject="GMX Keepalive test",
                    send_coords=(980, 160),
                )
            ),
        ) as mock_mail,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        assert hass.states.get("sensor.gmx_main_status").state == STATUS_IDLE
        assert hass.states.get("binary_sensor.gmx_main_login_required").state == "off"

        # Press button to trigger activity + mail
        await hass.services.async_call(
            "button",
            "press",
            {"entity_id": "button.gmx_main_run_now"},
            blocking=True,
        )
        assert mock_act.await_count == 1
        assert mock_mail.await_count == 1

        status_state = hass.states.get("sensor.gmx_main_status")
        assert status_state.state == STATUS_OK
        assert status_state.attributes["active_days_this_month"] == 1
        assert hass.states.get("sensor.gmx_main_last_activity").state != "unknown"
        last_mail = hass.states.get("sensor.gmx_main_last_mail_sent")
        assert last_mail.attributes["last_subject"] == "GMX Keepalive test"

        # Second immediate press is suppressed by cooldown
        await hass.services.async_call(
            "button",
            "press",
            {"entity_id": "button.gmx_main_run_now"},
            blocking=True,
        )
        assert mock_act.await_count == 1

        # Services work directly and bypass button cooldown
        await hass.services.async_call(
            DOMAIN,
            SERVICE_RUN_ACTIVITY,
            {ATTR_ENTRY_ID: entry.entry_id},
            blocking=True,
        )
        assert mock_act.await_count == 2

        await hass.services.async_call(
            DOMAIN,
            SERVICE_SEND_MAIL,
            {
                ATTR_ENTRY_ID: entry.entry_id,
                ATTR_TARGET_EMAIL: "override@example.org",
                ATTR_SUBJECT: "Custom Subj",
                ATTR_BODY: "Custom Body",
            },
            blocking=True,
        )
        assert mock_mail.await_count == 2
        assert mock_mail.call_args.kwargs["target_email"] == "override@example.org"
        assert mock_mail.call_args.kwargs["subject"] == "Custom Subj"

        # Reload verifies Store persistence
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        reloaded_status = hass.states.get("sensor.gmx_main_status")
        assert reloaded_status.state == STATUS_OK
        assert reloaded_status.attributes["active_days_this_month"] == 1

    # Diagnostics redacts sensitive fields
    assert CONF_ADB_HOST in TO_REDACT
    assert CONF_TARGET_EMAIL in TO_REDACT
    assert CONF_TARGET_EMAIL in ISSUE_KEYS_TO_REDACT
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["entry"]["data"][CONF_ADB_HOST] == "**REDACTED**"
    assert diag["entry"]["data"][CONF_TARGET_EMAIL] == "**REDACTED**"

    # Unloading the last entry removes domain services
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert not hass.services.has_service(DOMAIN, SERVICE_RUN_ACTIVITY)
    assert not hass.services.has_service(DOMAIN, SERVICE_SEND_MAIL)


async def test_login_required_issue_created_and_cleared(hass: HomeAssistant) -> None:
    entry = _create_entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    issue_id = f"{ISSUE_LOGIN_REQUIRED_PREFIX}_{entry.entry_id}"
    issue_reg = ir.async_get(hass)

    with patch(
        "custom_components.gmx_keepalive.adb_client.GmxAdbClient.async_run_activity",
        new=AsyncMock(side_effect=GmxLoginRequiredError("login needed")),
    ):
        await hass.services.async_call(
            "button",
            "press",
            {"entity_id": "button.gmx_main_run_now"},
            blocking=True,
        )

    assert hass.states.get("sensor.gmx_main_status").state == STATUS_LOGIN_REQUIRED
    assert hass.states.get("binary_sensor.gmx_main_login_required").state == "on"
    assert issue_reg.async_get_issue(DOMAIN, issue_id) is not None

    # Next successful activity clears repair issue and login_required sensor
    with patch(
        "custom_components.gmx_keepalive.adb_client.GmxAdbClient.async_run_activity",
        new=AsyncMock(return_value=ActivityResult(timestamp=datetime.now(UTC))),
    ):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_RUN_ACTIVITY,
            {ATTR_ENTRY_ID: entry.entry_id},
            blocking=True,
        )

    assert hass.states.get("sensor.gmx_main_status").state == STATUS_OK
    assert hass.states.get("binary_sensor.gmx_main_login_required").state == "off"
    assert issue_reg.async_get_issue(DOMAIN, issue_id) is None


async def test_scheduler_night_pause_and_adb_error(hass: HomeAssistant) -> None:
    entry = _create_entry(hass, night_pause=True)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data

    # Night pause skips scheduled run
    with (
        patch(
            "custom_components.gmx_keepalive.coordinator.dt_util.now",
            return_value=datetime(2026, 12, 25, 2, 0, tzinfo=UTC),
        ),
        patch(
            "custom_components.gmx_keepalive.adb_client.GmxAdbClient.async_run_activity",
            new=AsyncMock(),
        ) as mock_act,
    ):
        await coordinator.async_refresh()
        assert mock_act.await_count == 0

    # Daytime with due schedule triggers ADB call; connection error marks adb_error
    coordinator.state.next_scheduled_run = datetime.now(UTC) - timedelta(hours=1)
    with (
        patch(
            "custom_components.gmx_keepalive.coordinator.dt_util.now",
            return_value=datetime(2026, 12, 25, 12, 0, tzinfo=UTC),
        ),
        patch(
            "custom_components.gmx_keepalive.adb_client.GmxAdbClient.async_run_activity",
            new=AsyncMock(side_effect=GmxAdbConnectionError("unreachable")),
        ),
    ):
        await coordinator.async_refresh()
        assert coordinator.state.status == STATUS_ADB_ERROR

    with pytest.raises(ValueError, match="Target email"):
        await coordinator.async_trigger_mail(target_email="   ")
