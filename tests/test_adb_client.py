"""Tests for GmxAdbClient with mocked adb-shell device."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from adb_shell.exceptions import InvalidResponseError, TcpTimeoutException
from homeassistant.core import HomeAssistant

from custom_components.gmx_keepalive.adb_client import (
    GmxAdbClient,
    load_or_create_adb_signer,
)
from custom_components.gmx_keepalive.exceptions import (
    GmxAdbAuthError,
    GmxAdbConnectionError,
    GmxAppNotInstalledError,
    GmxLoginRequiredError,
    GmxUiInteractionError,
)

INBOX_XML = """<?xml version='1.0' encoding='UTF-8'?>
<hierarchy rotation="0">
  <node bounds="[0,0][1080,2400]">
    <node text="Posteingang" resource-id="de.gmx.mobile.android.mail:id/inbox" bounds="[100,100][400,200]" />
  </node>
</hierarchy>
"""

LOGIN_XML = """<?xml version='1.0' encoding='UTF-8'?>
<hierarchy rotation="0">
  <node bounds="[0,0][1080,2400]">
    <node password="true" class="android.widget.EditText" bounds="[100,500][980,620]" />
  </node>
</hierarchy>
"""

COMPOSE_XML = """<?xml version='1.0' encoding='UTF-8'?>
<hierarchy rotation="0">
  <node bounds="[0,0][1080,2400]">
    <node content-desc="Senden" resource-id="de.gmx.mobile.android.mail:id/menu_send" clickable="true" enabled="true" bounds="[920,100][1040,220]" />
  </node>
</hierarchy>
"""


def _make_client(hass: HomeAssistant, tmp_path: Path) -> GmxAdbClient:
    return GmxAdbClient(
        hass,
        host="android.example.invalid",
        port=5555,
        key_path=tmp_path / "adbkey",
        settle_seconds=0,
        sync_seconds=0,
    )


def _mock_device(shell_side_effect):
    dev = MagicMock()
    dev.shell.side_effect = shell_side_effect
    return dev


def test_load_or_create_adb_signer(tmp_path: Path) -> None:
    key_path = tmp_path / "keys" / "test_adbkey"
    signer1 = load_or_create_adb_signer(key_path)
    signer2 = load_or_create_adb_signer(key_path)
    assert key_path.is_file()
    assert Path(f"{key_path}.pub").is_file()
    assert signer1.GetPublicKey() == signer2.GetPublicKey()


async def test_test_connection_ok_and_missing_app(
    hass: HomeAssistant, tmp_path: Path
) -> None:
    client = _make_client(hass, tmp_path)
    dev_ok = _mock_device(lambda cmd: "package:/data/app/gmx.apk\n")
    with patch(
        "custom_components.gmx_keepalive.adb_client.AdbDeviceTcp",
        return_value=dev_ok,
    ):
        assert await client.async_test_connection() is True
    dev_ok.close.assert_called_once()

    dev_missing = _mock_device(lambda cmd: "")
    with (
        patch(
            "custom_components.gmx_keepalive.adb_client.AdbDeviceTcp",
            return_value=dev_missing,
        ),
        pytest.raises(GmxAppNotInstalledError),
    ):
        await client.async_test_connection()
    dev_missing.close.assert_called_once()


async def test_connection_and_auth_error_mapping(
    hass: HomeAssistant, tmp_path: Path
) -> None:
    client = _make_client(hass, tmp_path)

    dev_timeout = MagicMock()
    dev_timeout.connect.side_effect = TcpTimeoutException("timeout")
    with (
        patch(
            "custom_components.gmx_keepalive.adb_client.AdbDeviceTcp",
            return_value=dev_timeout,
        ),
        pytest.raises(GmxAdbConnectionError),
    ):
        await client.async_test_connection()

    dev_auth = MagicMock()
    dev_auth.connect.side_effect = InvalidResponseError("bad rsa")
    with (
        patch(
            "custom_components.gmx_keepalive.adb_client.AdbDeviceTcp",
            return_value=dev_auth,
        ),
        pytest.raises(GmxAdbAuthError),
    ):
        await client.async_test_connection()


async def test_run_activity_success_and_login_abort(
    hass: HomeAssistant, tmp_path: Path
) -> None:
    client = _make_client(hass, tmp_path)
    cmds: list[str] = []

    def ok_shell(cmd: str) -> str:
        cmds.append(cmd)
        if "uiautomator dump" in cmd:
            return INBOX_XML
        return ""

    dev = _mock_device(ok_shell)
    with patch(
        "custom_components.gmx_keepalive.adb_client.AdbDeviceTcp",
        return_value=dev,
    ):
        result = await client.async_run_activity()
    assert result.refreshed is True
    assert result.swipe_coords == (540, 600, 540, 1680)
    assert any("input swipe 540 600 540 1680 400" in c for c in cmds)
    assert cmds[-1] == "input keyevent KEYCODE_HOME"
    dev.close.assert_called_once()

    dev_login = _mock_device(lambda cmd: LOGIN_XML if "uiautomator dump" in cmd else "")
    with (
        patch(
            "custom_components.gmx_keepalive.adb_client.AdbDeviceTcp",
            return_value=dev_login,
        ),
        pytest.raises(GmxLoginRequiredError),
    ):
        await client.async_run_activity()
    dev_login.close.assert_called_once()


async def test_send_keepalive_mail_escaping_and_tap(
    hass: HomeAssistant, tmp_path: Path
) -> None:
    client = _make_client(hass, tmp_path)
    cmds: list[str] = []

    def mail_shell(cmd: str) -> str:
        cmds.append(cmd)
        if "uiautomator dump" in cmd:
            return COMPOSE_XML
        return ""

    dev = _mock_device(mail_shell)
    with patch(
        "custom_components.gmx_keepalive.adb_client.AdbDeviceTcp",
        return_value=dev,
    ):
        res = await client.async_send_keepalive_mail(
            target_email="recipient@example.org",
            subject="Hello $(id)",
            body="Line 'one' & two",
        )
    assert res.send_coords == (980, 160)
    intent_cmds = [c for c in cmds if c.startswith("am start ")]
    assert len(intent_cmds) == 1
    assert "'Hello $(id)'" in intent_cmds[0]
    assert "mailto:recipient@example.org" in intent_cmds[0]
    assert "input tap 980 160" in cmds
    dev.close.assert_called_once()


async def test_send_keepalive_mail_missing_send_button(
    hass: HomeAssistant, tmp_path: Path
) -> None:
    client = _make_client(hass, tmp_path)
    dev = _mock_device(lambda cmd: INBOX_XML if "uiautomator dump" in cmd else "")
    with (
        patch(
            "custom_components.gmx_keepalive.adb_client.AdbDeviceTcp",
            return_value=dev,
        ),
        pytest.raises(GmxUiInteractionError),
    ):
        await client.async_send_keepalive_mail(
            target_email="recipient@example.org",
            subject="Subj",
            body="Body",
        )
    dev.close.assert_called_once()
