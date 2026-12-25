"""Tests for GMX Mail Keepalive config flow and options flow."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.gmx_keepalive.const import (
    CONF_ACCOUNT_LABEL,
    CONF_ACTIVITY_INTERVAL_DAYS,
    CONF_ADB_HOST,
    CONF_ADB_KEY_PATH,
    CONF_ADB_PORT,
    CONF_CUSTOM_BODY_TEMPLATE,
    CONF_JITTER_MINUTES,
    CONF_MAIL_ENABLED,
    CONF_MAIL_INTERVAL_DAYS,
    CONF_MONTHLY_TARGET_DAYS,
    CONF_NIGHT_PAUSE,
    CONF_PACKAGE_NAME,
    CONF_SUBJECT_PREFIX,
    CONF_TARGET_EMAIL,
    DEFAULT_PACKAGE_NAME,
    DOMAIN,
)
from custom_components.gmx_keepalive.exceptions import (
    GmxAdbAuthError,
    GmxAdbConnectionError,
    GmxAppNotInstalledError,
)

BASE_USER_INPUT = {
    CONF_ACCOUNT_LABEL: "GMX Main",
    CONF_ADB_HOST: "android.example.invalid",
    CONF_ADB_PORT: 5555,
    CONF_ADB_KEY_PATH: "",
    CONF_PACKAGE_NAME: DEFAULT_PACKAGE_NAME,
    CONF_MAIL_ENABLED: True,
    CONF_TARGET_EMAIL: "target@example.org",
    CONF_ACTIVITY_INTERVAL_DAYS: 2,
    CONF_MAIL_INTERVAL_DAYS: 30,
    CONF_NIGHT_PAUSE: True,
}


async def test_user_flow_happy_path(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    with (
        patch(
            "custom_components.gmx_keepalive.config_flow.GmxAdbClient.async_test_connection",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "custom_components.gmx_keepalive.async_setup_entry",
            return_value=True,
        ),
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"], BASE_USER_INPUT
        )
        await hass.async_block_till_done()

    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["title"] == "GMX Main"
    assert result2["data"][CONF_ADB_HOST] == "android.example.invalid"
    assert result2["data"][CONF_TARGET_EMAIL] == "target@example.org"


async def test_user_flow_validation_errors(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    bad_email = {**BASE_USER_INPUT, CONF_TARGET_EMAIL: "not-an-email"}
    res_email = await hass.config_entries.flow.async_configure(
        result["flow_id"], bad_email
    )
    assert res_email["type"] is FlowResultType.FORM
    assert res_email["errors"][CONF_TARGET_EMAIL] == "invalid_email"

    for exc, expected_err in (
        (GmxAdbConnectionError("down"), "cannot_connect"),
        (GmxAdbAuthError("denied"), "adb_auth_required"),
        (GmxAppNotInstalledError("missing"), "app_not_installed"),
    ):
        with patch(
            "custom_components.gmx_keepalive.config_flow.GmxAdbClient.async_test_connection",
            new=AsyncMock(side_effect=exc),
        ):
            res_err = await hass.config_entries.flow.async_configure(
                result["flow_id"], BASE_USER_INPUT
            )
        assert res_err["type"] is FlowResultType.FORM
        assert res_err["errors"]["base"] == expected_err


async def test_reconfigure_and_options_flow(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="GMX Main",
        unique_id="android.example.invalid:5555:gmx main",
        data=BASE_USER_INPUT,
    )
    entry.add_to_hass(hass)

    reconf = await entry.start_reconfigure_flow(hass)
    assert reconf["type"] is FlowResultType.FORM
    assert reconf["step_id"] == "reconfigure"

    updated_input = {**BASE_USER_INPUT, CONF_ACTIVITY_INTERVAL_DAYS: 3}
    with (
        patch(
            "custom_components.gmx_keepalive.config_flow.GmxAdbClient.async_test_connection",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "custom_components.gmx_keepalive.async_setup_entry",
            return_value=True,
        ),
    ):
        reconf_done = await hass.config_entries.flow.async_configure(
            reconf["flow_id"], updated_input
        )
        await hass.async_block_till_done()
    assert reconf_done["type"] is FlowResultType.ABORT
    assert reconf_done["reason"] == "reconfigure_successful"
    assert entry.data[CONF_ACTIVITY_INTERVAL_DAYS] == 3

    opt_init = await hass.config_entries.options.async_init(entry.entry_id)
    assert opt_init["type"] is FlowResultType.FORM

    opt_bad = await hass.config_entries.options.async_configure(
        opt_init["flow_id"],
        {
            CONF_ACTIVITY_INTERVAL_DAYS: 2,
            CONF_MONTHLY_TARGET_DAYS: 12,
            CONF_MAIL_ENABLED: True,
            CONF_TARGET_EMAIL: "invalid",
            CONF_MAIL_INTERVAL_DAYS: 30,
            CONF_SUBJECT_PREFIX: "GMX Ping",
            CONF_CUSTOM_BODY_TEMPLATE: "",
            CONF_NIGHT_PAUSE: True,
            CONF_JITTER_MINUTES: 30,
        },
    )
    assert opt_bad["type"] is FlowResultType.FORM
    assert opt_bad["errors"][CONF_TARGET_EMAIL] == "invalid_email"

    opt_ok = await hass.config_entries.options.async_configure(
        opt_init["flow_id"],
        {
            CONF_ACTIVITY_INTERVAL_DAYS: 2,
            CONF_MONTHLY_TARGET_DAYS: 14,
            CONF_MAIL_ENABLED: True,
            CONF_TARGET_EMAIL: "updated@example.org",
            CONF_MAIL_INTERVAL_DAYS: 21,
            CONF_SUBJECT_PREFIX: "GMX Ping",
            CONF_CUSTOM_BODY_TEMPLATE: "Alive {date} {token}",
            CONF_NIGHT_PAUSE: False,
            CONF_JITTER_MINUTES: 15,
        },
    )
    assert opt_ok["type"] is FlowResultType.CREATE_ENTRY
    assert opt_ok["data"][CONF_MONTHLY_TARGET_DAYS] == 14
    assert opt_ok["data"][CONF_TARGET_EMAIL] == "updated@example.org"
