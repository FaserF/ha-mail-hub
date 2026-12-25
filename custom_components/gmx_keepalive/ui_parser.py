"""Pure XML parser helpers for Android uiautomator dumps."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

_BOUNDS_RE = re.compile(r"^\[(\d+),(\d+)\]\[(\d+),(\d+)\]$")

_LOGIN_TEXT_MARKERS = (
    "passwort",
    "password",
    "einloggen",
    "anmelden",
    "log in",
    "sign in",
    "zwei-faktor",
    "two-factor",
    "captcha",
    "bestätigungscode",
    "verification code",
    "konto hinzufügen",
    "add account",
)

_LOGIN_ID_MARKERS = (
    "login_button",
    "btn_login",
    "password_input",
    "input_password",
    "username_input",
    "auth_password",
    "two_factor",
    "captcha",
)

_INBOX_MARKERS = (
    "posteingang",
    "inbox",
    "message_list",
    "mail_list",
    "folder_list",
    "swipe_refresh",
)

_SEND_EXACT_LABELS = (
    "senden",
    "send",
    "e-mail senden",
    "nachricht senden",
    "send email",
    "send message",
)

_SEND_ID_MARKERS = (
    "action_send",
    "menu_send",
    "compose_send",
    "btn_send",
    "send_button",
)

DEFAULT_SWIPE_REGION: tuple[int, int, int, int] = (540, 500, 540, 1400)


def _extract_xml_payload(raw_output: str) -> str:
    """Strip any non-XML CLI prefix/suffix emitted by uiautomator dump."""
    if not raw_output:
        return ""
    for marker in ("<?xml", "<hierarchy"):
        idx = raw_output.find(marker)
        if idx != -1:
            return raw_output[idx:].strip()
    return ""


def _parse_root(xml_text: str) -> ET.Element | None:
    """Parse uiautomator XML safely, returning None on empty or malformed input."""
    payload = _extract_xml_payload(xml_text)
    if not payload:
        return None
    try:
        return ET.fromstring(payload)
    except ET.ParseError:
        return None


def parse_bounds_rect(bounds_str: str) -> tuple[int, int, int, int] | None:
    """Parse an Android bounds string '[x1,y1][x2,y2]' into four integers."""
    if not bounds_str:
        return None
    match = _BOUNDS_RE.match(bounds_str.strip())
    if not match:
        return None
    x1, y1, x2, y2 = (int(group) for group in match.groups())
    if x2 <= x1 or y2 <= y1:
        return None
    return (x1, y1, x2, y2)


def parse_bounds(bounds_str: str) -> tuple[int, int] | None:
    """Parse an Android bounds string '[x1,y1][x2,y2]' into center (cx, cy)."""
    rect = parse_bounds_rect(bounds_str)
    if rect is None:
        return None
    x1, y1, x2, y2 = rect
    return ((x1 + x2) // 2, (y1 + y2) // 2)


def _node_attrs_lower(node: ET.Element) -> tuple[str, str, str, str]:
    """Return lower-cased (text, content_desc, resource_id, class_name)."""
    return (
        (node.attrib.get("text") or "").strip().lower(),
        (node.attrib.get("content-desc") or "").strip().lower(),
        (node.attrib.get("resource-id") or "").strip().lower(),
        (node.attrib.get("class") or "").strip().lower(),
    )


def detect_login_required(xml_text: str) -> bool:
    """Return True if the uiautomator XML represents a login, 2FA, or onboarding view."""
    root = _parse_root(xml_text)
    if root is None:
        return False

    has_password_field = False
    has_login_marker = False
    has_inbox_marker = False

    for node in root.iter("node"):
        text, desc, res_id, cls = _node_attrs_lower(node)
        is_password_attr = node.attrib.get("password", "").lower() == "true"

        if is_password_attr or (
            "edittext" in cls and any(k in res_id for k in ("password", "passwort"))
        ):
            has_password_field = True

        if any(marker in res_id for marker in _LOGIN_ID_MARKERS):
            has_login_marker = True
        elif any(
            marker == text or marker == desc or marker in text or marker in desc
            for marker in _LOGIN_TEXT_MARKERS
        ):
            has_login_marker = True

        if any(marker in res_id for marker in _INBOX_MARKERS) or text in (
            "posteingang",
            "inbox",
        ):
            has_inbox_marker = True

    if has_password_field:
        return True
    if has_inbox_marker:
        return False
    return has_login_marker


def find_send_button(xml_text: str) -> tuple[int, int] | None:
    """Locate the Send button center coordinates in a compose screen XML dump."""
    root = _parse_root(xml_text)
    if root is None:
        return None

    fallback_coords: tuple[int, int] | None = None

    for node in root.iter("node"):
        text, desc, res_id, _ = _node_attrs_lower(node)
        clickable = node.attrib.get("clickable", "").lower() == "true"
        enabled = node.attrib.get("enabled", "true").lower() != "false"
        if not enabled:
            continue

        id_tail = res_id.rsplit("/", 1)[-1] if "/" in res_id else res_id
        matches_id = any(marker == id_tail or marker in id_tail for marker in _SEND_ID_MARKERS)
        matches_label = text in _SEND_EXACT_LABELS or desc in _SEND_EXACT_LABELS
        if not (matches_id or matches_label):
            continue

        coords = parse_bounds(node.attrib.get("bounds") or "")
        if coords is None:
            continue
        if clickable:
            return coords
        if fallback_coords is None:
            fallback_coords = coords

    return fallback_coords


def find_inbox_swipe_region(xml_text: str) -> tuple[int, int, int, int]:
    """Compute pull-to-refresh swipe coordinates (x1, y1, x2, y2) from screen bounds."""
    root = _parse_root(xml_text)
    if root is None:
        return DEFAULT_SWIPE_REGION

    max_width = 0
    max_height = 0
    for node in root.iter("node"):
        rect = parse_bounds_rect(node.attrib.get("bounds") or "")
        if rect is None:
            continue
        _, _, x2, y2 = rect
        max_width = max(max_width, x2)
        max_height = max(max_height, y2)

    if max_width < 100 or max_height < 200:
        return DEFAULT_SWIPE_REGION

    x_center = max_width // 2
    y_start = int(max_height * 0.25)
    y_end = int(max_height * 0.70)
    return (x_center, y_start, x_center, y_end)
