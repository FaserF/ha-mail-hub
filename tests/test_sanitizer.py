"""Tests for HTML sanitization, MIME decoding, and invoice/order hint extraction."""

from __future__ import annotations

from custom_components.mail_hub.sanitizer import (
    classify_message_hints,
    decode_mime_header,
    html_to_text,
    make_snippet,
    sanitize_html,
)


def test_decode_mime_header() -> None:
    assert (
        decode_mime_header("=?utf-8?b?UmVjaG51bmcgbMO2c2NoZW4=?=") == "Rechnung löschen"
    )
    assert decode_mime_header(None) == ""
    assert decode_mime_header("Plain Subject") == "Plain Subject"


def test_sanitize_html_strips_dangerous_tags_and_attrs() -> None:
    dirty = (
        '<div><p onclick="alert(1)">Hello</p>'
        "<script>evil()</script>"
        '<iframe src="https://evil.test"></iframe>'
        '<a href="javascript:alert(1)">bad</a>'
        '<a href="https://example.org">ok</a></div>'
    )
    clean = sanitize_html(dirty)
    assert "<script" not in clean
    assert "<iframe" not in clean
    assert "onclick" not in clean
    assert "javascript:" not in clean
    assert "https://example.org" in clean


def test_html_to_text_and_snippet() -> None:
    assert (
        html_to_text("<style>body{}</style><p>Hello &amp; world</p>") == "Hello & world"
    )
    assert make_snippet("", "<p>Preview text here</p>", length=10).endswith("…")
    assert make_snippet("Short", "", length=50) == "Short"


def test_classify_message_hints() -> None:
    hints, amount, order = classify_message_hints(
        "Ihre Rechnung RE-2026-12345",
        "shop@example.org",
        "Gesamtbetrag: 49,99 EUR",
    )
    assert "invoices" in hints
    assert amount == "49,99 EUR"
    assert order == "RE-2026-12345"

    hints2, _, order2 = classify_message_hints(
        "Order #AB12345 shipped",
        "store@example.org",
        "Tracking ready",
    )
    assert "orders" in hints2
    assert order2 == "AB12345"
