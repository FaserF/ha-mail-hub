"""Per-account DataUpdateCoordinator for Mail Hub (sync + optional keepalive)."""

from __future__ import annotations

import logging
import random
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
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

from .const import (
    CONF_FOLDER,
    CONF_KEEPALIVE_BODY_TEMPLATE,
    CONF_KEEPALIVE_ENABLED,
    CONF_KEEPALIVE_INTERVAL_DAYS,
    CONF_KEEPALIVE_MAIL_ENABLED,
    CONF_KEEPALIVE_MAIL_INTERVAL_DAYS,
    CONF_KEEPALIVE_MONTHLY_TARGET_DAYS,
    CONF_KEEPALIVE_SUBJECT_PREFIX,
    CONF_KEEPALIVE_TARGET_EMAIL,
    CONF_MAX_UNREAD,
    CONF_NIGHT_PAUSE,
    CONF_PROVIDER,
    CONF_SCAN_INTERVAL_MINUTES,
    DEFAULT_FOLDER,
    DEFAULT_JITTER_MINUTES,
    DEFAULT_MAX_UNREAD,
    DEFAULT_SCAN_INTERVAL_MINUTES,
    DOMAIN,
    ISSUE_APP_MISSING_PREFIX,
    ISSUE_AUTH_PREFIX,
    MANUAL_RUN_COOLDOWN_SECONDS,
    NIGHT_PAUSE_END_HOUR,
    NIGHT_PAUSE_START_HOUR,
    STATUS_AUTH_REQUIRED,
    STATUS_ERROR,
    STATUS_KEEPALIVE_OK,
    STATUS_OK,
    STATUS_SYNCING,
    STORAGE_VERSION,
)
from .exceptions import (
    GmxAppNotInstalledError,
    MailAuthError,
    MailConnectionError,
    MailHubError,
)
from .message_generator import generate_keepalive_message
from .models import AccountState, KeepaliveState
from .providers.base import MailProvider, get_provider_spec

_LOGGER = logging.getLogger(__name__)


def is_night_quiet_window(now: datetime | None = None) -> bool:
    """Return True if local time falls in the quiet window (23:00-06:00)."""
    current = now if now is not None else dt_util.now()
    return current.hour >= NIGHT_PAUSE_START_HOUR or current.hour < NIGHT_PAUSE_END_HOUR


def compute_next_run(
    base_time: datetime,
    interval_days: int,
    jitter_minutes: int = DEFAULT_JITTER_MINUTES,
) -> datetime:
    """Compute next scheduled UTC timestamp with symmetric jitter."""
    days = max(int(interval_days), 1)
    jitter = (
        random.randint(-jitter_minutes, jitter_minutes) if jitter_minutes > 0 else 0
    )
    return base_time + timedelta(days=days, minutes=jitter)


class MailAccountCoordinator(DataUpdateCoordinator[AccountState]):
    """Coordinator managing unread inbox polling and optional keepalive per account."""

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        provider: MailProvider,
    ) -> None:
        self.config_entry = config_entry
        self.provider = provider
        self._spec = get_provider_spec(
            config_entry.data.get(CONF_PROVIDER) or provider.provider_id
        )
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{config_entry.entry_id}"
        )
        self._state = AccountState(
            keepalive=KeepaliveState(monthly_target_days=self.monthly_target_days)
        )
        self._loaded = False
        self._last_keepalive_manual = 0.0

        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{config_entry.entry_id}",
            update_interval=timedelta(minutes=self.scan_interval_minutes),
            config_entry=config_entry,
        )

    def _opt(self, key: str, default: Any) -> Any:
        if key in self.config_entry.options:
            return self.config_entry.options[key]
        return self.config_entry.data.get(key, default)

    @property
    def provider_id(self) -> str:
        return self._spec.provider_id

    @property
    def scan_interval_minutes(self) -> int:
        return max(
            int(self._opt(CONF_SCAN_INTERVAL_MINUTES, DEFAULT_SCAN_INTERVAL_MINUTES)),
            1,
        )

    @property
    def max_unread(self) -> int:
        return max(int(self._opt(CONF_MAX_UNREAD, DEFAULT_MAX_UNREAD)), 1)

    @property
    def folder(self) -> str:
        return str(self._opt(CONF_FOLDER, DEFAULT_FOLDER) or DEFAULT_FOLDER)

    @property
    def night_pause(self) -> bool:
        return bool(self._opt(CONF_NIGHT_PAUSE, False))

    @property
    def keepalive_enabled(self) -> bool:
        return bool(self._opt(CONF_KEEPALIVE_ENABLED, self._spec.supports_keepalive))

    @property
    def keepalive_interval_days(self) -> int:
        return int(
            self._opt(CONF_KEEPALIVE_INTERVAL_DAYS, self._spec.default_keepalive_days)
        )

    @property
    def keepalive_mail_enabled(self) -> bool:
        return bool(self._opt(CONF_KEEPALIVE_MAIL_ENABLED, False))

    @property
    def keepalive_mail_interval_days(self) -> int:
        return int(
            self._opt(
                CONF_KEEPALIVE_MAIL_INTERVAL_DAYS,
                self._spec.default_keepalive_mail_days,
            )
        )

    @property
    def keepalive_target_email(self) -> str:
        return str(self._opt(CONF_KEEPALIVE_TARGET_EMAIL, "") or "").strip()

    @property
    def monthly_target_days(self) -> int:
        return int(
            self._opt(
                CONF_KEEPALIVE_MONTHLY_TARGET_DAYS,
                self._spec.default_monthly_target_days,
            )
        )

    @property
    def keepalive_subject_prefix(self) -> str:
        return str(
            self._opt(CONF_KEEPALIVE_SUBJECT_PREFIX, self._spec.default_subject_prefix)
        )

    @property
    def keepalive_body_template(self) -> str:
        return str(self._opt(CONF_KEEPALIVE_BODY_TEMPLATE, "") or "")

    @property
    def state(self) -> AccountState:
        return self._state

    @property
    def _auth_issue_id(self) -> str:
        return f"{ISSUE_AUTH_PREFIX}_{self.config_entry.entry_id}"

    @property
    def _app_issue_id(self) -> str:
        return f"{ISSUE_APP_MISSING_PREFIX}_{self.config_entry.entry_id}"

    async def async_load_state(self) -> None:
        if self._loaded:
            return
        raw = await self._store.async_load()
        self._state.keepalive = KeepaliveState.from_dict(
            raw, monthly_target_days=self.monthly_target_days
        )
        self._state.keepalive.prune_active_dates(dt_util.now().strftime("%Y-%m"))
        self.data = self._state
        self._loaded = True

    async def _async_save_keepalive(self) -> None:
        self._state.keepalive.monthly_target_days = self.monthly_target_days
        await self._store.async_save(self._state.keepalive.to_dict())

    def _create_issue(
        self, issue_id: str, translation_key: str, severity: ir.IssueSeverity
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
                "target": self.provider.target_label,
            },
        )

    def _clear_issue(self, issue_id: str) -> None:
        ir.async_delete_issue(self.hass, DOMAIN, issue_id)

    async def _async_update_data(self) -> AccountState:
        await self.async_load_state()
        now_local = dt_util.now()
        now_utc = datetime.now(UTC)
        self._state.keepalive.prune_active_dates(now_local.strftime("%Y-%m"))
        if self.night_pause and is_night_quiet_window(now_local):
            return self._state

        self._state.status = STATUS_SYNCING
        self._state.last_error = None
        try:
            unread = await self.provider.async_fetch_unread(
                limit=self.max_unread, folder=self.folder
            )
            self._state.messages = unread
            self._state.unread_count = len(unread)
            self._state.last_sync = now_utc
            self._state.auth_required = False
            self._state.status = STATUS_OK
            self._clear_issue(self._auth_issue_id)

            if self.keepalive_enabled:
                ka = self._state.keepalive
                act_due = (
                    ka.next_scheduled_run is None or now_utc >= ka.next_scheduled_run
                )
                mail_due = (
                    self.keepalive_mail_enabled
                    and bool(self.keepalive_target_email)
                    and (ka.next_mail_run is None or now_utc >= ka.next_mail_run)
                )
                if act_due or mail_due:
                    await self._async_execute_keepalive(
                        run_activity=act_due, run_mail=mail_due
                    )
        except MailAuthError as err:
            self._state.auth_required = True
            self._state.status = STATUS_AUTH_REQUIRED
            self._state.last_error = str(err)
            self._create_issue(
                self._auth_issue_id, "auth_required", ir.IssueSeverity.WARNING
            )
            raise ConfigEntryAuthFailed(str(err)) from err
        except MailConnectionError as err:
            self._state.status = STATUS_ERROR
            self._state.last_error = str(err)
            raise UpdateFailedUnreachable(str(err)) from err
        except GmxAppNotInstalledError as err:
            self._state.status = STATUS_ERROR
            self._state.last_error = str(err)
            self._create_issue(
                self._app_issue_id, "app_not_installed", ir.IssueSeverity.ERROR
            )
            raise UpdateFailed(str(err)) from err
        except MailHubError as err:
            self._state.status = STATUS_ERROR
            self._state.last_error = str(err)
            raise UpdateFailed(str(err)) from err
        return self._state

    async def async_run_keepalive(
        self, *, send_mail: bool | None = None, bypass_cooldown: bool = False
    ) -> AccountState:
        await self.async_load_state()
        now_mono = time.monotonic()
        if (
            not bypass_cooldown
            and self._last_keepalive_manual > 0
            and (now_mono - self._last_keepalive_manual) < MANUAL_RUN_COOLDOWN_SECONDS
        ):
            return self._state
        self._last_keepalive_manual = now_mono
        do_mail = (
            (self.keepalive_mail_enabled and bool(self.keepalive_target_email))
            if send_mail is None
            else (send_mail and bool(self.keepalive_target_email))
        )
        await self._async_execute_keepalive(run_activity=True, run_mail=do_mail)
        self.async_set_updated_data(self._state)
        return self._state

    async def _async_execute_keepalive(
        self, *, run_activity: bool, run_mail: bool
    ) -> None:
        now_local = dt_util.now()
        now_utc = datetime.now(UTC)
        ka = self._state.keepalive

        if run_activity:
            res = await self.provider.async_run_keepalive()
            ka.last_activity = res.timestamp
            ka.record_active_date(now_local.strftime("%Y-%m-%d"))
            ka.next_scheduled_run = compute_next_run(
                now_utc, self.keepalive_interval_days
            )

        if run_mail:
            subject, body = generate_keepalive_message(
                subject_prefix=self.keepalive_subject_prefix,
                custom_body_template=self.keepalive_body_template,
                now=now_utc,
            )
            mail_res = await self.provider.async_send_mail(
                target_email=self.keepalive_target_email,
                subject=subject,
                body=body,
            )
            ka.last_mail_sent = mail_res.timestamp
            ka.last_subject = mail_res.subject
            ka.record_active_date(now_local.strftime("%Y-%m-%d"))
            ka.next_mail_run = compute_next_run(
                now_utc, self.keepalive_mail_interval_days
            )

        self._state.status = STATUS_KEEPALIVE_OK
        self._state.auth_required = False
        self._clear_issue(self._auth_issue_id)
        self._clear_issue(self._app_issue_id)
        await self._async_save_keepalive()
