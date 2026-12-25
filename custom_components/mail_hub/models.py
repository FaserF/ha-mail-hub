"""Data models for Mail Hub messages, accounts, and keepalive state."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any

from .const import STATUS_IDLE


def _iso_or_none(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _parse_iso(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


@dataclass(slots=True)
class MailMessageSummary:
    """Lightweight unread or search result metadata (no full body)."""

    uid: str
    account_id: str
    account_label: str
    provider: str
    subject: str
    sender: str
    date: str
    snippet: str = ""
    is_unread: bool = True
    has_attachments: bool = False
    folder: str = "INBOX"
    category_hints: list[str] = field(default_factory=list)
    amount_hint: str | None = None
    order_hint: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize summary to a JSON-safe dict."""
        return asdict(self)


@dataclass(slots=True)
class MailMessageDetail:
    """Full email detail loaded on demand with sanitized HTML."""

    uid: str
    account_id: str
    account_label: str
    provider: str
    subject: str
    sender: str
    date: str
    to: str = ""
    cc: str = ""
    snippet: str = ""
    is_unread: bool = True
    has_attachments: bool = False
    folder: str = "INBOX"
    body_text: str = ""
    body_html_sanitized: str = ""
    category_hints: list[str] = field(default_factory=list)
    amount_hint: str | None = None
    order_hint: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize full message detail to a JSON-safe dict."""
        return asdict(self)


@dataclass(slots=True)
class ActivityResult:
    """Result of executing a keepalive app/IMAP activity action."""

    timestamp: datetime
    refreshed: bool = True
    swipe_coords: tuple[int, int, int, int] | None = None


@dataclass(slots=True)
class MailSendResult:
    """Result of sending a mail via ADB or API/SMTP."""

    timestamp: datetime
    target_email: str
    subject: str
    send_coords: tuple[int, int] = (0, 0)


@dataclass(slots=True)
class KeepaliveState:
    """Persisted keepalive state for one mail account."""

    last_activity: datetime | None = None
    last_mail_sent: datetime | None = None
    active_dates_this_month: list[str] = field(default_factory=list)
    monthly_target_days: int = 0
    next_scheduled_run: datetime | None = None
    next_mail_run: datetime | None = None
    last_subject: str | None = None

    @property
    def active_days_this_month(self) -> int:
        return len(set(self.active_dates_this_month))

    def prune_active_dates(self, year_month: str) -> None:
        prefix = f"{year_month}-"
        self.active_dates_this_month = sorted(
            {d for d in self.active_dates_this_month if d.startswith(prefix)}
        )

    def record_active_date(self, day_iso: str) -> None:
        self.active_dates_this_month.append(day_iso)
        self.prune_active_dates(day_iso[:7])

    def to_dict(self) -> dict[str, Any]:
        raw = asdict(self)
        raw["last_activity"] = _iso_or_none(self.last_activity)
        raw["last_mail_sent"] = _iso_or_none(self.last_mail_sent)
        raw["next_scheduled_run"] = _iso_or_none(self.next_scheduled_run)
        raw["next_mail_run"] = _iso_or_none(self.next_mail_run)
        return raw

    @classmethod
    def from_dict(
        cls, data: dict[str, Any] | None, *, monthly_target_days: int = 0
    ) -> KeepaliveState:
        if not isinstance(data, dict):
            return cls(monthly_target_days=monthly_target_days)
        raw_dates = data.get("active_dates_this_month")
        dates = (
            [str(d) for d in raw_dates if isinstance(d, str)]
            if isinstance(raw_dates, list)
            else []
        )
        return cls(
            last_activity=_parse_iso(data.get("last_activity")),
            last_mail_sent=_parse_iso(data.get("last_mail_sent")),
            active_dates_this_month=sorted(set(dates)),
            monthly_target_days=monthly_target_days,
            next_scheduled_run=_parse_iso(data.get("next_scheduled_run")),
            next_mail_run=_parse_iso(data.get("next_mail_run")),
            last_subject=str(data["last_subject"])
            if data.get("last_subject")
            else None,
        )


@dataclass(slots=True)
class AccountState:
    """Runtime state snapshot for one Mail Hub account coordinator."""

    status: str = STATUS_IDLE
    unread_count: int = 0
    messages: list[MailMessageSummary] = field(default_factory=list)
    last_sync: datetime | None = None
    auth_required: bool = False
    last_error: str | None = None
    keepalive: KeepaliveState = field(default_factory=KeepaliveState)
