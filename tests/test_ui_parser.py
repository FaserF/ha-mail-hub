"""Tests for GMX Mail Keepalive UI XML parser."""

from __future__ import annotations

from custom_components.gmx_keepalive.ui_parser import (
    DEFAULT_SWIPE_REGION,
    detect_login_required,
    find_inbox_swipe_region,
    find_send_button,
    parse_bounds,
    parse_bounds_rect,
)

INBOX_DE_XML = """UI hierchary dumped to: /sdcard/window_dump.xml
<?xml version='1.0' encoding='UTF-8' standalone='yes' ?>
<hierarchy rotation="0">
  <node index="0" bounds="[0,0][1080,2400]" class="android.widget.FrameLayout">
    <node text="Posteingang" resource-id="de.gmx.mobile.android.mail:id/toolbar_title" bounds="[100,100][500,180]" />
    <node resource-id="de.gmx.mobile.android.mail:id/message_list" bounds="[0,200][1080,2200]" />
  </node>
</hierarchy>
"""

INBOX_EN_XML = """<?xml version='1.0' encoding='UTF-8'?>
<hierarchy rotation="0">
  <node bounds="[0,0][720,1280]">
    <node text="Inbox" resource-id="de.gmx.mobile.android.mail:id/inbox_title" bounds="[50,50][300,100]" />
    <node text="Sign in to newsletter" bounds="[40,300][680,380]" />
  </node>
</hierarchy>
"""

LOGIN_DE_XML = """<?xml version='1.0' encoding='UTF-8'?>
<hierarchy rotation="0">
  <node bounds="[0,0][1080,2400]">
    <node text="E-Mail-Adresse" class="android.widget.EditText" bounds="[100,400][980,520]" />
    <node text="" password="true" class="android.widget.EditText" bounds="[100,560][980,680]" />
    <node text="Login" resource-id="de.gmx.mobile.android.mail:id/login_button" clickable="true" bounds="[100,720][980,840]" />
  </node>
</hierarchy>
"""

TWO_FA_XML = """<?xml version='1.0' encoding='UTF-8'?>
<hierarchy rotation="0">
  <node bounds="[0,0][1080,2400]">
    <node text="Zwei-Faktor-Authentifizierung" bounds="[100,400][980,500]" />
    <node text="Bestätigungscode" class="android.widget.EditText" bounds="[100,550][980,670]" />
  </node>
</hierarchy>
"""

COMPOSE_DE_XML = """<?xml version='1.0' encoding='UTF-8'?>
<hierarchy rotation="0">
  <node bounds="[0,0][1080,2400]">
    <node content-desc="Senden" resource-id="de.gmx.mobile.android.mail:id/menu_send" clickable="true" enabled="true" bounds="[920,100][1040,220]" />
  </node>
</hierarchy>
"""

COMPOSE_EN_FALLBACK_XML = """<?xml version='1.0' encoding='UTF-8'?>
<hierarchy rotation="0">
  <node bounds="[0,0][1080,2400]">
    <node content-desc="Send" clickable="false" enabled="true" bounds="[900,80][1020,200]" />
    <node text="Send" clickable="false" enabled="false" bounds="[100,100][200,200]" />
  </node>
</hierarchy>
"""


def test_parse_bounds_and_rect() -> None:
    assert parse_bounds_rect("[10,20][110,220]") == (10, 20, 110, 220)
    assert parse_bounds("[10,20][110,220]") == (60, 120)
    assert parse_bounds("[100,100][50,200]") is None
    assert parse_bounds("invalid") is None
    assert parse_bounds("") is None


def test_detect_login_required_inbox_vs_login() -> None:
    assert detect_login_required(INBOX_DE_XML) is False
    assert detect_login_required(INBOX_EN_XML) is False
    assert detect_login_required(LOGIN_DE_XML) is True
    assert detect_login_required(TWO_FA_XML) is True
    assert detect_login_required("") is False
    assert detect_login_required("<broken") is False


def test_find_send_button() -> None:
    assert find_send_button(COMPOSE_DE_XML) == (980, 160)
    assert find_send_button(COMPOSE_EN_FALLBACK_XML) == (960, 140)
    assert find_send_button(INBOX_DE_XML) is None
    assert find_send_button("not xml") is None


def test_find_inbox_swipe_region() -> None:
    assert find_inbox_swipe_region(INBOX_DE_XML) == (540, 600, 540, 1680)
    assert find_inbox_swipe_region(INBOX_EN_XML) == (360, 320, 360, 896)
    assert find_inbox_swipe_region("") == DEFAULT_SWIPE_REGION
    assert (
        find_inbox_swipe_region("<hierarchy><node bounds='[0,0][50,50]'/></hierarchy>")
        == DEFAULT_SWIPE_REGION
    )
