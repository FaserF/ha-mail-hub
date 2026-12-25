"""Data models for the GMX Mail Keepalive integration."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any

from .const import DEFAULT_MONTHLY_TARGET_DAYS, STATUS_IDLE


@dataclass(slots=True)
class ActivityResult:
    """Result of launching the GMX Mail app and syncing the inbox."""

    timestamp: datetime
    refreshed: bool = True
    swipe_coords: tuple[int, int, int, int] | None = None


@dataclass(slots=True)
class MailSendResult:
    """Result of sending a keepalive email via the GMX Mail app."""

    timestamp: datetime
    target_email: str
    subject: str
    send_coords: tuple[int, int]


def _parse_iso_datetime(value: Any) -> datetime | None:
    """Parse an ISO-8601 timestamp string into a datetime or None."""
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _iso_or_none(value: datetime | None) -> str | None:
    """Serialize a datetime to ISO-8601 string or None."""
    return value.isoformat() if value is not None else None


@dataclass(slots=True)
class KeepaliveState:
    """Persisted coordinator state for one GMX Mail Keepalive entry."""

    status: str = STATUS_IDLE
    last_activity: datetime | None = None
    last_mail_sent: datetime | None = None
    active_dates_this_month: list[str] = field(default_factory=list)
    monthly_target_days: int = DEFAULT_MONTHLY_TARGET_DAYS
    next_scheduled_run: datetime | None = None
    next_mail_run: datetime | None = None
    login_required: bool = False
    last_subject: str | None = None
    last_error: str | None = None

    @property
    def active_days_this_month(self) -> int:
        """Return count of distinct active calendar days recorded this month."""
        return len(set(self.active_dates_this_month))

    def prune_active_dates(self, year_month: str) -> None:
        """Retain only sorted unique dates matching the given YYYY-MM prefix."""
        prefix = f"{year_month}-"
        self.active_dates_this_month = sorted(
            {d for d in self.active_dates_this_month if d.startswith(prefix)}
        )

    def record_active_date(self, day_iso: str) -> None:
        """Record an active YYYY-MM-DD date and prune older months."""
        year_month = day_iso[:7]
        self.active_dates_this_month.append(day_iso)
        self.prune_active_dates(year_month)

    def to_dict(self) -> dict[str, Any]:
        """Serialize state to a JSON-compatible dictionary for HA Store."""
        raw = asdict(self)
        raw["last_activity"] = _iso_or_none(self.last_activity)
        raw["last_mail_sent"] = _iso_or_none(self.last_mail_sent)
        raw["next_scheduled_run"] = _iso_or_none(self.next_scheduled_run)
        raw["next_mail_run"] = _iso_or_none(self.next_mail_run)
        return raw

    @classmethod
    def from_dict(
        cls,
        data: dict[str, Any] | None,
        *,
        monthly_target_days: int = DEFAULT_MONTHLY_TARGET_DAYS,
    ) -> KeepaliveState:
        """Restore state defensively from a stored dictionary."""
        if not isinstance(data, dict):
            return cls(monthly_target_days=monthly_target_days)
        raw_dates = data.get("active_dates_this_month")
        dates = (
            [str(item) for item in raw_dates if isinstance(item, str)]
            if isinstance(raw_dates, list)
            else []
        )
        return cls(
            status=str(data.get("status") or STATUS_IDLE),
            last_activity=_parse_iso_datetime(data.get("last_activity")),
            last_mail_sent=_parse_iso_datetime(data.get("last_mail_sent")),
            active_dates_this_month=sorted(set(dates)),
            monthly_target_days=monthly_target_days,
            next_scheduled_run=_parse_iso_datetime(data.get("next_scheduled_run")),
            next_mail_run=_parse_iso_datetime(data.get("next_mail_run")),
            login_required=bool(data.get("login_required", False)),
            last_subject=(
                str(data["last_subject"]) if data.get("last_subject") else None
            ),
            last_error=str(data["last_error"]) if data.get("last_error") else None,
        )
