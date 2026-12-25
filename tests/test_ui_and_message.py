"""Tests for Mail Hub UI XML parser and offline message generator."""

from __future__ import annotations

import random
from datetime import UTC, datetime

from custom_components.mail_hub.message_generator import generate_keepalive_message
from custom_components.mail_hub.ui_parser import (
    DEFAULT_SWIPE_REGION,
    detect_login_required,
    find_inbox_swipe_region,
    find_send_button,
    parse_bounds,
)

INBOX_XML = """UI hierchary dumped to: /sdcard/window_dump.xml
<?xml version='1.0' encoding='UTF-8'?>
<hierarchy><node bounds="[0,0][1080,2400]">
  <node text="Posteingang" resource-id="de.gmx.mobile.android.mail:id/inbox" bounds="[100,100][400,200]" />
</node></hierarchy>"""

LOGIN_XML = """<?xml version='1.0' encoding='UTF-8'?>
<hierarchy><node bounds="[0,0][1080,2400]">
  <node password="true" class="android.widget.EditText" bounds="[100,500][980,620]" />
</node></hierarchy>"""

COMPOSE_XML = """<?xml version='1.0' encoding='UTF-8'?>
<hierarchy><node bounds="[0,0][1080,2400]">
  <node content-desc="Senden" resource-id="de.gmx.mobile.android.mail:id/menu_send" clickable="true" enabled="true" bounds="[920,100][1040,220]" />
</node></hierarchy>"""


def test_ui_parser_core() -> None:
    assert parse_bounds("[10,20][110,220]") == (60, 120)
    assert parse_bounds("bad") is None
    assert detect_login_required(INBOX_XML) is False
    assert detect_login_required(LOGIN_XML) is True
    assert find_send_button(COMPOSE_XML) == (980, 160)
    assert find_send_button(INBOX_XML) is None
    assert find_inbox_swipe_region(INBOX_XML) == (540, 600, 540, 1680)
    assert find_inbox_swipe_region("") == DEFAULT_SWIPE_REGION


def test_message_generator_seeded_and_custom() -> None:
    fixed = datetime(2026, 12, 25, 14, 30, tzinfo=UTC)
    s1, b1 = generate_keepalive_message(
        subject_prefix="Ping", now=fixed, rng=random.Random(42)
    )
    s2, b2 = generate_keepalive_message(
        subject_prefix="Ping", now=fixed, rng=random.Random(42)
    )
    assert (s1, b1) == (s2, b2)
    _, body = generate_keepalive_message(
        custom_body_template="OK {date} {time} {token} {unknown}",
        now=fixed,
        rng=random.Random(1),
    )
    assert "2026-12-25 14:30" in body
    assert "{unknown}" in body
