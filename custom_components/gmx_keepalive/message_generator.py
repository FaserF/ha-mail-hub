"""Offline short random email generator for GMX Mail Keepalive."""

from __future__ import annotations

import random
import secrets
from datetime import UTC, datetime

_DEFAULT_TEMPLATES = (
    "Kurzer Aktivitätscheck am {date} um {time} UTC (ID: {token}).",
    "Automatische Keepalive-Nachricht ({date} {time} UTC, Ref: {token}).",
    "Postfach-Check erfolgreich ausgelöst am {date} (Kennung: {token}).",
    "Kleines Lebenszeichen vom {date}, {time} UTC [#{token}].",
    "Routine-Ping für das Postfach am {date} ({token}).",
    "Short mailbox keepalive ping on {date} at {time} UTC (ID: {token}).",
)


class _SafeFormatDict(dict[str, str]):
    """Leave unknown template placeholders intact instead of raising KeyError."""

    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def generate_keepalive_message(
    *,
    subject_prefix: str = "GMX Keepalive",
    custom_body_template: str = "",
    now: datetime | None = None,
    rng: random.Random | None = None,
) -> tuple[str, str]:
    """Generate a short (subject, body) pair locally without any network calls."""
    timestamp = now.astimezone(UTC) if now is not None else datetime.now(UTC)
    date_str = timestamp.strftime("%Y-%m-%d")
    time_str = timestamp.strftime("%H:%M")

    if rng is not None:
        token = f"{rng.randrange(0, 16**6):06x}"
        chooser = rng.choice
    else:
        token = secrets.token_hex(3)
        chooser = random.choice

    prefix = subject_prefix.strip() or "GMX Keepalive"
    subject = f"{prefix} {date_str} [{token}]"

    template = custom_body_template.strip()
    if not template:
        template = chooser(_DEFAULT_TEMPLATES)

    values = _SafeFormatDict(date=date_str, time=time_str, token=token)
    body = template.format_map(values)
    return subject, body
