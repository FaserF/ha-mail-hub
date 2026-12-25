"""DataUpdateCoordinator for GMX Mail Keepalive."""

from __future__ import annotations

import logging
import random
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)
from homeassistant.util import dt as dt_util

try:
    from homeassistant.helpers.update_coordinator import (  # type: ignore[attr-defined]
        UpdateFailedUnreachable,
    )
except ImportError:  # pragma: no cover - older HA compatibility
    UpdateFailedUnreachable = UpdateFailed  # type: ignore[misc, assignment]

from .adb_client import GmxAdbClient
from .const import (
    CONF_ACTIVITY_INTERVAL_DAYS,
    CONF_CUSTOM_BODY_TEMPLATE,
    CONF_JITTER_MINUTES,
    CONF_MAIL_ENABLED,
    CONF_MAIL_INTERVAL_DAYS,
    CONF_MONTHLY_TARGET_DAYS,
    CONF_NIGHT_PAUSE,
    CONF_SUBJECT_PREFIX,
    CONF_TARGET_EMAIL,
    DEFAULT_ACTIVITY_INTERVAL_DAYS,
    DEFAULT_CUSTOM_BODY_TEMPLATE,
    DEFAULT_JITTER_MINUTES,
    DEFAULT_MAIL_ENABLED,
    DEFAULT_MAIL_INTERVAL_DAYS,
    DEFAULT_MONTHLY_TARGET_DAYS,
    DEFAULT_NIGHT_PAUSE,
    DEFAULT_SUBJECT_PREFIX,
    DOMAIN,
    ISSUE_APP_NOT_INSTALLED_PREFIX,
    ISSUE_LOGIN_REQUIRED_PREFIX,
    MANUAL_RUN_COOLDOWN_SECONDS,
    NIGHT_PAUSE_END_HOUR,
    NIGHT_PAUSE_START_HOUR,
    STATUS_ADB_ERROR,
    STATUS_LOGIN_REQUIRED,
    STATUS_MAIL_SEND_FAILED,
    STATUS_OK,
    STATUS_RUNNING,
    STORAGE_VERSION,
)
from .exceptions import (
    GmxAdbAuthError,
    GmxAdbConnectionError,
    GmxAppNotInstalledError,
    GmxKeepaliveError,
    GmxLoginRequiredError,
    GmxUiInteractionError,
)
from .message_generator import generate_keepalive_message
from .models import KeepaliveState

_LOGGER = logging.getLogger(__name__)


def is_night_quiet_window(now: datetime | None = None) -> bool:
    """Return True if local time falls in the night quiet window (23:00-06:00)."""
    current = now if now is not None else dt_util.now()
    hour = current.hour
    return hour >= NIGHT_PAUSE_START_HOUR or hour < NIGHT_PAUSE_END_HOUR


def compute_next_run(
    base_time: datetime,
    interval_days: int,
    jitter_minutes: int,
    *,
    rng: random.Random | None = None,
) -> datetime:
    """Compute the next scheduled UTC timestamp with symmetric random jitter."""
    days = max(int(interval_days), 1)
    jitter_cap = max(int(jitter_minutes), 0)
    if jitter_cap > 0:
        offset_minutes = (
            rng.randint(-jitter_cap, jitter_cap)
            if rng is not None
            else random.randint(-jitter_cap, jitter_cap)
        )
    else:
        offset_minutes = 0
    return base_time + timedelta(days=days, minutes=offset_minutes)


class GmxKeepaliveCoordinator(DataUpdateCoordinator[KeepaliveState]):
    """Coordinator managing scheduled GMX Mail App activity and keepalive emails."""

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        client: GmxAdbClient,
    ) -> None:
        self.config_entry = config_entry
        self.client = client
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{config_entry.entry_id}"
        )
        self._state = KeepaliveState(monthly_target_days=self.monthly_target_days)
        self._loaded = False
        self._last_manual_monotonic = 0.0

        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{config_entry.entry_id}",
            update_interval=timedelta(hours=1),
            config_entry=config_entry,
        )

    def _opt(self, key: str, default: Any) -> Any:
        """Read setting from options first, then entry data, then default."""
        if key in self.config_entry.options:
            return self.config_entry.options[key]
        return self.config_entry.data.get(key, default)

    @property
    def activity_interval_days(self) -> int:
        return int(
            self._opt(CONF_ACTIVITY_INTERVAL_DAYS, DEFAULT_ACTIVITY_INTERVAL_DAYS)
        )

    @property
    def monthly_target_days(self) -> int:
        return int(self._opt(CONF_MONTHLY_TARGET_DAYS, DEFAULT_MONTHLY_TARGET_DAYS))

    @property
    def mail_enabled(self) -> bool:
        return bool(self._opt(CONF_MAIL_ENABLED, DEFAULT_MAIL_ENABLED))

    @property
    def target_email(self) -> str:
        return str(self._opt(CONF_TARGET_EMAIL, "") or "").strip()

    @property
    def mail_interval_days(self) -> int:
        return int(self._opt(CONF_MAIL_INTERVAL_DAYS, DEFAULT_MAIL_INTERVAL_DAYS))

    @property
    def subject_prefix(self) -> str:
        return str(self._opt(CONF_SUBJECT_PREFIX, DEFAULT_SUBJECT_PREFIX))

    @property
    def custom_body_template(self) -> str:
        return str(self._opt(CONF_CUSTOM_BODY_TEMPLATE, DEFAULT_CUSTOM_BODY_TEMPLATE))

    @property
    def night_pause(self) -> bool:
        return bool(self._opt(CONF_NIGHT_PAUSE, DEFAULT_NIGHT_PAUSE))

    @property
    def jitter_minutes(self) -> int:
        return int(self._opt(CONF_JITTER_MINUTES, DEFAULT_JITTER_MINUTES))

    @property
    def state(self) -> KeepaliveState:
        """Return the current KeepaliveState snapshot."""
        return self._state

    @property
    def _login_issue_id(self) -> str:
        return f"{ISSUE_LOGIN_REQUIRED_PREFIX}_{self.config_entry.entry_id}"

    @property
    def _app_issue_id(self) -> str:
        return f"{ISSUE_APP_NOT_INSTALLED_PREFIX}_{self.config_entry.entry_id}"

    async def async_load_state(self) -> None:
        """Load persisted keepalive state from HA storage once."""
        if self._loaded:
            return
        raw = await self._store.async_load()
        self._state = KeepaliveState.from_dict(
            raw, monthly_target_days=self.monthly_target_days
        )
        now_local = dt_util.now()
        self._state.prune_active_dates(now_local.strftime("%Y-%m"))
        self.data = self._state
        self._loaded = True

    async def _async_save_state(self) -> None:
        """Persist current state snapshot to HA storage."""
        self._state.monthly_target_days = self.monthly_target_days
        await self._store.async_save(self._state.to_dict())

    def _create_issue(
        self, issue_id: str, translation_key: str, *, severity: ir.IssueSeverity
    ) -> None:
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=severity,
            translation_key=translation_key,
            translation_placeholders={
                "account": self.config_entry.title,
                "package_name": self.client.package_name,
            },
        )

    def _clear_issue(self, issue_id: str) -> None:
        ir.async_delete_issue(self.hass, DOMAIN, issue_id)

    def _is_activity_due(self, now_utc: datetime) -> bool:
        if self._state.next_scheduled_run is None:
            return True
        return now_utc >= self._state.next_scheduled_run

    def _is_mail_due(self, now_utc: datetime) -> bool:
        if not self.mail_enabled or not self.target_email:
            return False
        if self._state.next_mail_run is None:
            return True
        return now_utc >= self._state.next_mail_run

    async def _async_update_data(self) -> KeepaliveState:
        """Hourly scheduler tick executing due activity and/or keepalive email."""
        await self.async_load_state()
        now_local = dt_util.now()
        now_utc = datetime.now(UTC)
        self._state.prune_active_dates(now_local.strftime("%Y-%m"))
        self._state.monthly_target_days = self.monthly_target_days

        if self.night_pause and is_night_quiet_window(now_local):
            _LOGGER.debug("Skipping scheduled GMX keepalive during night pause")
            return self._state

        run_activity = self._is_activity_due(now_utc)
        run_mail = self._is_mail_due(now_utc)
        if not run_activity and not run_mail:
            return self._state

        try:
            await self._async_execute(
                run_activity=run_activity,
                run_mail=run_mail,
                raise_on_error=True,
            )
        except GmxAdbConnectionError as err:
            raise UpdateFailedUnreachable(str(err)) from err
        except GmxKeepaliveError as err:
            raise UpdateFailed(str(err)) from err
        return self._state

    async def async_run_now(self, *, send_mail: bool | None = None) -> KeepaliveState:
        """Manually trigger an immediate run subject to anti-spam cooldown."""
        await self.async_load_state()
        now_mono = time.monotonic()
        if (
            self._last_manual_monotonic > 0
            and (now_mono - self._last_manual_monotonic) < MANUAL_RUN_COOLDOWN_SECONDS
        ):
            _LOGGER.debug("Manual GMX keepalive run ignored due to cooldown")
            return self._state
        self._last_manual_monotonic = now_mono

        do_mail = (
            (self.mail_enabled and bool(self.target_email))
            if send_mail is None
            else (send_mail and bool(self.target_email))
        )
        await self._async_execute(
            run_activity=True, run_mail=do_mail, raise_on_error=False
        )
        self.async_set_updated_data(self._state)
        return self._state

    async def async_trigger_activity(self) -> KeepaliveState:
        """Service handler to execute an app activity run immediately."""
        await self.async_load_state()
        await self._async_execute(
            run_activity=True, run_mail=False, raise_on_error=True
        )
        self.async_set_updated_data(self._state)
        return self._state

    async def async_trigger_mail(
        self,
        *,
        target_email: str | None = None,
        subject: str | None = None,
        body: str | None = None,
    ) -> KeepaliveState:
        """Service handler to send a keepalive email immediately."""
        await self.async_load_state()
        recipient = (target_email or self.target_email).strip()
        if not recipient:
            raise ValueError("Target email address must be configured or provided")
        await self._async_execute(
            run_activity=False,
            run_mail=True,
            target_email_override=recipient,
            subject_override=subject,
            body_override=body,
            raise_on_error=True,
        )
        self.async_set_updated_data(self._state)
        return self._state

    async def _async_execute(
        self,
        *,
        run_activity: bool,
        run_mail: bool,
        target_email_override: str | None = None,
        subject_override: str | None = None,
        body_override: str | None = None,
        raise_on_error: bool = False,
    ) -> None:
        """Execute activity and/or mail send, updating state, storage, and repairs."""
        self._state.status = STATUS_RUNNING
        self._state.last_error = None
        now_local = dt_util.now()
        now_utc = datetime.now(UTC)

        try:
            if run_activity:
                activity = await self.client.async_run_activity()
                self._state.last_activity = activity.timestamp
                self._state.record_active_date(now_local.strftime("%Y-%m-%d"))
                self._state.next_scheduled_run = compute_next_run(
                    now_utc, self.activity_interval_days, self.jitter_minutes
                )

            if run_mail:
                recipient = (target_email_override or self.target_email).strip()
                gen_subject, gen_body = generate_keepalive_message(
                    subject_prefix=self.subject_prefix,
                    custom_body_template=self.custom_body_template,
                    now=now_utc,
                )
                subject = (subject_override or "").strip() or gen_subject
                body = (body_override or "").strip() or gen_body
                mail_res = await self.client.async_send_keepalive_mail(
                    target_email=recipient,
                    subject=subject,
                    body=body,
                )
                self._state.last_mail_sent = mail_res.timestamp
                self._state.last_subject = mail_res.subject
                self._state.record_active_date(now_local.strftime("%Y-%m-%d"))
                self._state.next_mail_run = compute_next_run(
                    now_utc, self.mail_interval_days, self.jitter_minutes
                )
                if self._state.next_scheduled_run is None:
                    self._state.next_scheduled_run = compute_next_run(
                        now_utc, self.activity_interval_days, self.jitter_minutes
                    )

            self._state.status = STATUS_OK
            self._state.login_required = False
            self._clear_issue(self._login_issue_id)
            self._clear_issue(self._app_issue_id)
            await self._async_save_state()
        except GmxLoginRequiredError as err:
            self._state.login_required = True
            self._state.status = STATUS_LOGIN_REQUIRED
            self._state.last_error = str(err)
            self._create_issue(
                self._login_issue_id,
                "login_required",
                severity=ir.IssueSeverity.WARNING,
            )
            await self._async_save_state()
            if raise_on_error:
                raise
        except GmxAppNotInstalledError as err:
            self._state.status = STATUS_ADB_ERROR
            self._state.last_error = str(err)
            self._create_issue(
                self._app_issue_id,
                "app_not_installed",
                severity=ir.IssueSeverity.ERROR,
            )
            await self._async_save_state()
            if raise_on_error:
                raise
        except (GmxAdbConnectionError, GmxAdbAuthError) as err:
            self._state.status = STATUS_ADB_ERROR
            self._state.last_error = str(err)
            await self._async_save_state()
            if raise_on_error:
                raise
        except GmxUiInteractionError as err:
            self._state.status = STATUS_MAIL_SEND_FAILED
            self._state.last_error = str(err)
            await self._async_save_state()
            if raise_on_error:
                raise
