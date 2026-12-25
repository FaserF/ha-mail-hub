"""Gmail REST API v1 provider backed by Home Assistant OAuth2Session."""

from __future__ import annotations

import base64
from datetime import UTC, datetime
from email.message import EmailMessage
from typing import TYPE_CHECKING, Any

import aiohttp

from ..const import (
    DEFAULT_FOLDER,
    NETWORK_TIMEOUT_SECONDS,
    PROVIDER_GMAIL_OAUTH,
    SEARCH_PRESETS,
)
from ..exceptions import MailAuthError, MailConnectionError, MailInteractionError
from ..models import (
    ActivityResult,
    MailMessageDetail,
    MailMessageSummary,
    MailSendResult,
)
from ..sanitizer import classify_message_hints, make_snippet, sanitize_html

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.config_entry_oauth2_flow import OAuth2Session

_GMAIL_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"


def _header(payload: dict[str, Any], name: str) -> str:
    target = name.lower()
    for item in payload.get("headers") or []:
        if str(item.get("name") or "").lower() == target:
            return str(item.get("value") or "")
    return ""


def _decode_b64url(data: str) -> str:
    if not data:
        return ""
    padded = data + "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii")).decode(
        "utf-8", errors="replace"
    )


def _walk_parts(payload: dict[str, Any]) -> tuple[str, str, bool]:
    plain_parts: list[str] = []
    html_parts: list[str] = []
    has_att = False

    def _visit(part: dict[str, Any]) -> None:
        nonlocal has_att
        mime = str(part.get("mimeType") or "").lower()
        body = part.get("body") or {}
        if part.get("filename"):
            has_att = True
        data = body.get("data")
        if data:
            decoded = _decode_b64url(str(data))
            if mime == "text/plain":
                plain_parts.append(decoded)
            elif mime == "text/html":
                html_parts.append(decoded)
        for child in part.get("parts") or []:
            _visit(child)

    _visit(payload)
    return "\n".join(plain_parts), "\n".join(html_parts), has_att


class GmailOAuthProvider:
    """Async Gmail API provider using HA Application Credentials OAuth2."""

    provider_id: str = PROVIDER_GMAIL_OAUTH

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        account_id: str,
        account_label: str,
        oauth_session: OAuth2Session,
    ) -> None:
        self._hass = hass
        self.account_id = account_id
        self.account_label = account_label
        self._oauth = oauth_session

    @property
    def target_label(self) -> str:
        return "gmail.googleapis.com"

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{_GMAIL_BASE}/{path.lstrip('/')}"
        try:
            resp = await self._oauth.async_request(
                method,
                url,
                params=params,
                json=json_body,
                timeout=aiohttp.ClientTimeout(total=NETWORK_TIMEOUT_SECONDS),
            )
        except (aiohttp.ClientError, TimeoutError) as err:
            raise MailConnectionError(f"Gmail API unreachable: {err}") from err
        if resp.status in (401, 403):
            raise MailAuthError(f"Gmail API authorization failed ({resp.status})")
        if resp.status >= 400:
            raise MailInteractionError(f"Gmail API error {resp.status}")
        if resp.status == 204:
            return {}
        return dict(await resp.json())

    async def async_test_connection(self) -> bool:
        await self._request("GET", "profile")
        return True

    async def _fetch_summary(self, msg_id: str, folder: str) -> MailMessageSummary:
        data = await self._request(
            "GET",
            f"messages/{msg_id}",
            params={
                "format": "metadata",
                "metadataHeaders": ["Subject", "From", "Date"],
            },
        )
        payload = data.get("payload") or {}
        subject = _header(payload, "Subject") or "(no subject)"
        sender = _header(payload, "From")
        snippet = str(data.get("snippet") or "")
        labels = set(data.get("labelIds") or [])
        hints, amount_hint, order_hint = classify_message_hints(
            subject, sender, snippet
        )
        return MailMessageSummary(
            uid=msg_id,
            account_id=self.account_id,
            account_label=self.account_label,
            provider=self.provider_id,
            subject=subject,
            sender=sender,
            date=_header(payload, "Date"),
            snippet=snippet,
            is_unread="UNREAD" in labels,
            folder=folder,
            category_hints=hints,
            amount_hint=amount_hint,
            order_hint=order_hint,
        )

    async def async_fetch_unread(
        self, *, limit: int = 50, folder: str = DEFAULT_FOLDER
    ) -> list[MailMessageSummary]:
        listing = await self._request(
            "GET",
            "messages",
            params={"q": "is:unread in:inbox", "maxResults": max(limit, 1)},
        )
        ids = [str(m["id"]) for m in (listing.get("messages") or []) if m.get("id")]
        return [await self._fetch_summary(mid, folder) for mid in ids[:limit]]

    async def async_get_message(
        self, uid: str, *, folder: str = DEFAULT_FOLDER
    ) -> MailMessageDetail:
        data = await self._request("GET", f"messages/{uid}", params={"format": "full"})
        payload = data.get("payload") or {}
        plain, raw_html, has_att = _walk_parts(payload)
        subject = _header(payload, "Subject") or "(no subject)"
        sender = _header(payload, "From")
        snippet = make_snippet(plain, raw_html) or str(data.get("snippet") or "")
        hints, amount_hint, order_hint = classify_message_hints(
            subject, sender, snippet
        )
        return MailMessageDetail(
            uid=uid,
            account_id=self.account_id,
            account_label=self.account_label,
            provider=self.provider_id,
            subject=subject,
            sender=sender,
            date=_header(payload, "Date"),
            to=_header(payload, "To"),
            cc=_header(payload, "Cc"),
            snippet=snippet,
            is_unread="UNREAD" in set(data.get("labelIds") or []),
            has_attachments=has_att,
            folder=folder,
            body_text=plain,
            body_html_sanitized=sanitize_html(raw_html),
            category_hints=hints,
            amount_hint=amount_hint,
            order_hint=order_hint,
        )

    async def async_mark_read(
        self, uid: str, *, is_read: bool = True, folder: str = DEFAULT_FOLDER
    ) -> bool:
        body = (
            {"removeLabelIds": ["UNREAD"]} if is_read else {"addLabelIds": ["UNREAD"]}
        )
        await self._request("POST", f"messages/{uid}/modify", json_body=body)
        return True

    async def async_delete_message(
        self, uid: str, *, folder: str = DEFAULT_FOLDER
    ) -> bool:
        await self._request("POST", f"messages/{uid}/trash")
        return True

    async def async_search_messages(
        self,
        *,
        query: str = "",
        preset: str = "",
        since_days: int = 30,
        limit: int = 50,
        folder: str = DEFAULT_FOLDER,
    ) -> list[MailMessageSummary]:
        parts = [f"newer_than:{max(since_days, 1)}d"]
        if query.strip():
            parts.append(query.strip())
        if preset and preset.lower() in SEARCH_PRESETS:
            joined = " OR ".join(SEARCH_PRESETS[preset.lower()])
            parts.append(f"({joined})")
        listing = await self._request(
            "GET",
            "messages",
            params={"q": " ".join(parts), "maxResults": max(limit, 1)},
        )
        ids = [str(m["id"]) for m in (listing.get("messages") or []) if m.get("id")]
        return [await self._fetch_summary(mid, folder) for mid in ids[:limit]]

    async def async_run_keepalive(self) -> ActivityResult:
        await self.async_test_connection()
        return ActivityResult(timestamp=datetime.now(UTC), refreshed=True)

    async def async_send_mail(
        self, *, target_email: str, subject: str, body: str
    ) -> MailSendResult:
        msg = EmailMessage()
        msg["To"] = target_email.strip()
        msg["Subject"] = subject
        msg.set_content(body, charset="utf-8")
        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
        await self._request("POST", "messages/send", json_body={"raw": raw})
        return MailSendResult(
            timestamp=datetime.now(UTC),
            target_email=target_email.strip(),
            subject=subject,
        )
