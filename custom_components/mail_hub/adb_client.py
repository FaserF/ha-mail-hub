"""Async TCP/ADB client wrapper using adb-shell for the GMX Mail Android app."""

from __future__ import annotations

import asyncio
import logging
import shlex
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from adb_shell.adb_device import AdbDeviceTcp
from adb_shell.auth.keygen import keygen
from adb_shell.auth.sign_pythonrsa import PythonRSASigner
from adb_shell.exceptions import (
    AdbCommandFailureException,
    AdbConnectionError,
    AdbTimeoutError,
    InvalidResponseError,
    TcpTimeoutException,
)

from .const import (
    DEFAULT_ADB_PORT,
    DEFAULT_GMX_PACKAGE_NAME,
    NETWORK_TIMEOUT_SECONDS,
    PROVIDER_GMX,
    REMOTE_DUMP_PATH,
    UI_SETTLE_SECONDS,
    UI_SYNC_SECONDS,
)
from .exceptions import (
    GmxAdbAuthError,
    GmxAdbConnectionError,
    GmxAppNotInstalledError,
    GmxLoginRequiredError,
    GmxUiInteractionError,
)
from .models import ActivityResult, MailSendResult
from .ui_parser import (
    detect_login_required,
    find_inbox_swipe_region,
    find_send_button,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

from datetime import UTC, datetime

_LOGGER = logging.getLogger(__name__)


def load_or_create_adb_signer(key_path: str | Path) -> PythonRSASigner:
    """Load an existing ADB RSA keypair or create one at key_path."""
    priv_path = Path(key_path)
    pub_path = Path(f"{priv_path}.pub")
    if not priv_path.is_file() or not pub_path.is_file():
        priv_path.parent.mkdir(parents=True, exist_ok=True)
        keygen(str(priv_path))
    priv_key = priv_path.read_text(encoding="utf-8")
    pub_key = pub_path.read_text(encoding="utf-8")
    return PythonRSASigner(pub_key, priv_key)


class GmxAdbClient:
    """Async client executing GMX Mail App actions over TCP/ADB."""

    provider_id: str = PROVIDER_GMX

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        host: str,
        port: int = DEFAULT_ADB_PORT,
        package_name: str = DEFAULT_GMX_PACKAGE_NAME,
        key_path: str | Path,
        timeout: int = NETWORK_TIMEOUT_SECONDS,
        settle_seconds: float = UI_SETTLE_SECONDS,
        sync_seconds: float = UI_SYNC_SECONDS,
    ) -> None:
        self._hass = hass
        self._host = host.strip()
        self._port = int(port)
        self._package_name = package_name.strip() or DEFAULT_GMX_PACKAGE_NAME
        self._key_path = Path(key_path)
        self._timeout = timeout
        self._settle_seconds = settle_seconds
        self._sync_seconds = sync_seconds
        self._lock = asyncio.Lock()

    @property
    def host(self) -> str:
        """Return the configured ADB host."""
        return self._host

    @property
    def port(self) -> int:
        """Return the configured ADB port."""
        return self._port

    @property
    def package_name(self) -> str:
        """Return the configured Android package name."""
        return self._package_name

    @property
    def target_label(self) -> str:
        """Return the target app identifier for repair issues."""
        return self._package_name

    def _connect_sync(self) -> AdbDeviceTcp:
        """Create and connect a synchronous AdbDeviceTcp session."""
        signer = load_or_create_adb_signer(self._key_path)
        device = AdbDeviceTcp(
            self._host,
            self._port,
            default_transport_timeout_s=float(self._timeout),
        )
        try:
            device.connect(
                rsa_keys=[signer],
                auth_timeout_s=float(self._timeout),
            )
        except InvalidResponseError as err:
            raise GmxAdbAuthError(
                f"ADB authentication rejected by {self._host}:{self._port}"
            ) from err
        except (
            TcpTimeoutException,
            AdbTimeoutError,
            AdbConnectionError,
            OSError,
        ) as err:
            raise GmxAdbConnectionError(
                f"Failed to connect to ADB device {self._host}:{self._port}"
            ) from err
        except Exception as err:
            msg = str(err).lower()
            if "auth" in msg or "rsa" in msg or "signature" in msg:
                raise GmxAdbAuthError(
                    f"ADB authentication failed for {self._host}:{self._port}"
                ) from err
            raise GmxAdbConnectionError(
                f"Unexpected ADB connection error for {self._host}:{self._port}"
            ) from err
        return device

    @staticmethod
    def _shell_sync(device: Any, command: str) -> str:
        """Execute a single ADB shell command with consistent exception mapping."""
        try:
            output = device.shell(command)
        except (
            TcpTimeoutException,
            AdbTimeoutError,
            AdbConnectionError,
            OSError,
        ) as err:
            raise GmxAdbConnectionError(f"ADB command timed out: {command}") from err
        except AdbCommandFailureException as err:
            raise GmxUiInteractionError(f"ADB command failed: {err}") from err
        return str(output or "")

    @staticmethod
    def _close_sync(device: Any | None) -> None:
        """Close the ADB device safely."""
        if device is None:
            return
        try:
            device.close()
        except OSError:
            _LOGGER.debug("Ignoring OSError while closing ADB connection")

    def _dump_ui_sync(self, device: Any) -> str:
        """Dump the current Android UI hierarchy XML and clean up afterward."""
        quoted_dump = shlex.quote(REMOTE_DUMP_PATH)
        cmd = f"uiautomator dump {quoted_dump} >/dev/null 2>&1 && cat {quoted_dump}"
        xml = self._shell_sync(device, cmd)
        self._shell_sync(device, f"rm -f {quoted_dump}")
        return xml

    def _test_connection_sync(self) -> bool:
        """Verify ADB connectivity and that the GMX Mail package is installed."""
        device: AdbDeviceTcp | None = None
        try:
            device = self._connect_sync()
            quoted_pkg = shlex.quote(self._package_name)
            output = self._shell_sync(device, f"pm path {quoted_pkg}")
            if "package:" not in output:
                raise GmxAppNotInstalledError(
                    f"Package {self._package_name} is not installed on {self._host}:{self._port}"
                )
            return True
        finally:
            self._close_sync(device)

    async def async_test_connection(self) -> bool:
        """Test ADB TCP connection and verify GMX Mail app installation."""
        async with self._lock:
            return await self._hass.async_add_executor_job(self._test_connection_sync)

    async def async_run_activity(self) -> ActivityResult:
        """Wake screen, launch GMX Mail app, verify login, pull-to-refresh, go Home."""
        async with self._lock:
            device = await self._hass.async_add_executor_job(self._connect_sync)
            try:
                quoted_pkg = shlex.quote(self._package_name)
                await self._hass.async_add_executor_job(
                    self._shell_sync, device, "input keyevent KEYCODE_WAKEUP"
                )
                await self._hass.async_add_executor_job(
                    self._shell_sync,
                    device,
                    f"monkey -p {quoted_pkg} -c android.intent.category.LAUNCHER 1",
                )
                if self._settle_seconds > 0:
                    await asyncio.sleep(self._settle_seconds)

                xml = await self._hass.async_add_executor_job(
                    self._dump_ui_sync, device
                )
                if detect_login_required(xml):
                    raise GmxLoginRequiredError(
                        "GMX Mail app requires manual login or 2FA verification"
                    )

                x1, y1, x2, y2 = find_inbox_swipe_region(xml)
                await self._hass.async_add_executor_job(
                    self._shell_sync,
                    device,
                    f"input swipe {x1} {y1} {x2} {y2} 400",
                )
                if self._sync_seconds > 0:
                    await asyncio.sleep(self._sync_seconds)

                await self._hass.async_add_executor_job(
                    self._shell_sync, device, "input keyevent KEYCODE_HOME"
                )
                return ActivityResult(
                    timestamp=datetime.now(UTC),
                    refreshed=True,
                    swipe_coords=(x1, y1, x2, y2),
                )
            finally:
                await self._hass.async_add_executor_job(self._close_sync, device)

    async def async_send_keepalive_mail(
        self,
        *,
        target_email: str,
        subject: str,
        body: str,
    ) -> MailSendResult:
        """Open GMX Mail compose via SENDTO mailto intent and tap the Send button."""
        async with self._lock:
            device = await self._hass.async_add_executor_job(self._connect_sync)
            try:
                quoted_pkg = shlex.quote(self._package_name)
                encoded_email = quote(target_email.strip(), safe="@._+-")
                mailto_uri = f"mailto:{encoded_email}"
                intent_cmd = (
                    "am start -a android.intent.action.SENDTO "
                    f"-d {shlex.quote(mailto_uri)} "
                    f"-p {quoted_pkg} "
                    f"--es android.intent.extra.SUBJECT {shlex.quote(subject)} "
                    f"--es android.intent.extra.TEXT {shlex.quote(body)}"
                )

                await self._hass.async_add_executor_job(
                    self._shell_sync, device, "input keyevent KEYCODE_WAKEUP"
                )
                await self._hass.async_add_executor_job(
                    self._shell_sync, device, intent_cmd
                )
                if self._settle_seconds > 0:
                    await asyncio.sleep(self._settle_seconds)

                xml = await self._hass.async_add_executor_job(
                    self._dump_ui_sync, device
                )
                if detect_login_required(xml):
                    raise GmxLoginRequiredError(
                        "GMX Mail app requires manual login before sending mail"
                    )

                send_coords = find_send_button(xml)
                if send_coords is None:
                    raise GmxUiInteractionError(
                        "Could not locate Send button in GMX Mail compose screen"
                    )

                cx, cy = send_coords
                await self._hass.async_add_executor_job(
                    self._shell_sync, device, f"input tap {cx} {cy}"
                )
                if self._sync_seconds > 0:
                    await asyncio.sleep(self._sync_seconds)

                await self._hass.async_add_executor_job(
                    self._shell_sync, device, "input keyevent KEYCODE_HOME"
                )
                return MailSendResult(
                    timestamp=datetime.now(UTC),
                    target_email=target_email.strip(),
                    subject=subject,
                    send_coords=send_coords,
                )
            finally:
                await self._hass.async_add_executor_job(self._close_sync, device)
