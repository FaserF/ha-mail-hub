"""HTML sanitization, MIME decoding, and invoice/order hint extraction."""

from __future__ import annotations

import html
import re
from email.header import decode_header, make_header

import bleach

from .const import SEARCH_PRESETS

_ALLOWED_TAGS = [
    "a",
    "abbr",
    "b",
    "blockquote",
    "br",
    "code",
    "div",
    "em",
    "h1",
    "h2",
    "h3",
    "h4",
    "hr",
    "i",
    "li",
    "ol",
    "p",
    "pre",
    "small",
    "span",
    "strong",
    "sub",
    "sup",
    "table",
    "tbody",
    "td",
    "th",
    "thead",
    "tr",
    "u",
    "ul",
]

_ALLOWED_ATTRIBUTES = {
    "a": ["href", "title", "rel"],
    "td": ["colspan", "rowspan"],
    "th": ["colspan", "rowspan"],
}

_ALLOWED_PROTOCOLS = ["http", "https", "mailto"]

_SCRIPT_STYLE_RE = re.compile(
    r"<(script|style|iframe|object|embed)[^>]*>.*?</\1>",
    re.IGNORECASE | re.DOTALL,
)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_AMOUNT_RE = re.compile(
    r"(?:EUR|€|USD|\$)\s*(\d{1,5}(?:[.,]\d{3})*[.,]\d{2})|"
    r"(\d{1,5}(?:[.,]\d{3})*[.,]\d{2})\s*(?:EUR|€|USD|\$)",
    re.IGNORECASE,
)
_ORDER_RE = re.compile(
    r"(?:bestell(?:nr|nummer|\.|ung)?|order(?:\s*(?:no|number|id|#))?|"
    r"rechnungs?(?:nr|nummer)?|invoice(?:\s*(?:no|number|#))?)"
    r"[:\s#-]*([A-Z0-9][A-Z0-9_-]{4,24})",
    re.IGNORECASE,
)


def decode_mime_header(value: str | None) -> str:
    """Safely decode an RFC 2047 MIME header value to UTF-8 str."""
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value))).strip()
    except (LookupError, ValueError, TypeError):
        return str(value).strip()


def sanitize_html(raw_html: str) -> str:
    """Sanitize untrusted email HTML strictly for safe rendering in Web-UI."""
    if not raw_html:
        return ""
    stripped = _SCRIPT_STYLE_RE.sub("", raw_html)
    return bleach.clean(
        stripped,
        tags=_ALLOWED_TAGS,
        attributes=_ALLOWED_ATTRIBUTES,
        protocols=_ALLOWED_PROTOCOLS,
        strip=True,
    )


def html_to_text(raw_html: str, max_length: int = 2000) -> str:
    """Convert email HTML to compact plain text snippet."""
    if not raw_html:
        return ""
    cleaned = _SCRIPT_STYLE_RE.sub(" ", raw_html)
    plain = html.unescape(_TAG_RE.sub(" ", cleaned))
    normalized = _WS_RE.sub(" ", plain).strip()
    return normalized[:max_length]


def make_snippet(text: str, raw_html: str = "", length: int = 180) -> str:
    """Build a short single-line preview snippet from text or HTML body."""
    source = text.strip() if text.strip() else html_to_text(raw_html, max_length=600)
    normalized = _WS_RE.sub(" ", source).strip()
    if len(normalized) <= length:
        return normalized
    return normalized[: length - 1].rstrip() + "…"


def classify_message_hints(
    subject: str, sender: str = "", snippet: str = ""
) -> tuple[list[str], str | None, str | None]:
    """Detect preset categories (invoices, orders, etc.) plus amount/order hints."""
    haystack = f"{subject} {sender} {snippet}".lower()
    hints = [
        preset
        for preset, keywords in SEARCH_PRESETS.items()
        if any(keyword in haystack for keyword in keywords)
    ]
    amount_match = _AMOUNT_RE.search(f"{subject} {snippet}")
    amount_hint = amount_match.group(0).strip() if amount_match else None
    order_match = _ORDER_RE.search(f"{subject} {snippet}")
    order_hint = order_match.group(1).strip() if order_match else None
    return hints, amount_hint, order_hint
