"""Microsoft Exchange Online (Graph API v1.0) provider backed by HA OAuth2Session."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import aiohttp

from ..const import (
    DEFAULT_FOLDER,
    NETWORK_TIMEOUT_SECONDS,
    PROVIDER_EXCHANGE_GRAPH,
    SEARCH_PRESETS,
)
from ..exceptions import MailAuthError, MailConnectionError, MailInteractionError
from ..models import (
    ActivityResult,
    MailMessageDetail,
    MailMessageSummary,
    MailSendResult,
)
from ..sanitizer import classify_message_hints, html_to_text, sanitize_html

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.config_entry_oauth2_flow import OAuth2Session

_GRAPH_BASE = "https://graph.microsoft.com/v1.0/me"


def _fmt_addr(obj: dict[str, Any] | None) -> str:
    if not isinstance(obj, dict):
        return ""
    addr = obj.get("emailAddress") or {}
    name = str(addr.get("name") or "").strip()
    email = str(addr.get("address") or "").strip()
    return f"{name} <{email}>" if name and email else (email or name)


class ExchangeGraphProvider:
    """Async Microsoft Graph provider for Exchange Online / Developer Tenants."""

    provider_id: str = PROVIDER_EXCHANGE_GRAPH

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
        return "graph.microsoft.com"

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        url = f"{_GRAPH_BASE}/{path.lstrip('/')}"
        try:
            resp = await self._oauth.async_request(
                method,
                url,
                params=params,
                json=json_body,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=NETWORK_TIMEOUT_SECONDS),
            )
        except (aiohttp.ClientError, TimeoutError) as err:
            raise MailConnectionError(f"Microsoft Graph unreachable: {err}") from err
        if resp.status in (401, 403):
            raise MailAuthError(f"Microsoft Graph auth failed ({resp.status})")
        if resp.status >= 400:
            raise MailInteractionError(f"Microsoft Graph error {resp.status}")
        if resp.status in (202, 204):
            return {}
        return dict(await resp.json())

    def _to_summary(self, item: dict[str, Any], folder: str) -> MailMessageSummary:
        subject = str(item.get("subject") or "(no subject)")
        sender = _fmt_addr(item.get("from"))
        snippet = str(item.get("bodyPreview") or "")
        hints, amount_hint, order_hint = classify_message_hints(
            subject, sender, snippet
        )
        return MailMessageSummary(
            uid=str(item.get("id") or ""),
            account_id=self.account_id,
            account_label=self.account_label,
            provider=self.provider_id,
            subject=subject,
            sender=sender,
            date=str(item.get("receivedDateTime") or ""),
            snippet=snippet,
            is_unread=not bool(item.get("isRead", False)),
            has_attachments=bool(item.get("hasAttachments", False)),
            folder=folder,
            category_hints=hints,
            amount_hint=amount_hint,
            order_hint=order_hint,
        )

    async def async_test_connection(self) -> bool:
        await self._request("GET", "", params={"$select": "id,mail"})
        return True

    async def async_fetch_unread(
        self, *, limit: int = 50, folder: str = DEFAULT_FOLDER
    ) -> list[MailMessageSummary]:
        data = await self._request(
            "GET",
            "mailFolders/inbox/messages",
            params={
                "$filter": "isRead eq false",
                "$top": max(limit, 1),
                "$orderby": "receivedDateTime desc",
                "$select": "id,subject,from,receivedDateTime,bodyPreview,isRead,hasAttachments",
            },
        )
        return [self._to_summary(m, folder) for m in (data.get("value") or [])]

    async def async_get_message(
        self, uid: str, *, folder: str = DEFAULT_FOLDER
    ) -> MailMessageDetail:
        item = await self._request(
            "GET",
            f"messages/{uid}",
            params={
                "$select": "id,subject,from,toRecipients,ccRecipients,receivedDateTime,bodyPreview,body,isRead,hasAttachments"
            },
        )
        body_obj = item.get("body") or {}
        raw_content = str(body_obj.get("content") or "")
        is_html = str(body_obj.get("contentType") or "").lower() == "html"
        subject = str(item.get("subject") or "(no subject)")
        sender = _fmt_addr(item.get("from"))
        snippet = str(item.get("bodyPreview") or "")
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
            date=str(item.get("receivedDateTime") or ""),
            to=", ".join(_fmt_addr(r) for r in (item.get("toRecipients") or [])),
            cc=", ".join(_fmt_addr(r) for r in (item.get("ccRecipients") or [])),
            snippet=snippet,
            is_unread=not bool(item.get("isRead", False)),
            has_attachments=bool(item.get("hasAttachments", False)),
            folder=folder,
            body_text=html_to_text(raw_content) if is_html else raw_content,
            body_html_sanitized=sanitize_html(raw_content) if is_html else "",
            category_hints=hints,
            amount_hint=amount_hint,
            order_hint=order_hint,
        )

    async def async_mark_read(
        self, uid: str, *, is_read: bool = True, folder: str = DEFAULT_FOLDER
    ) -> bool:
        await self._request(
            "PATCH", f"messages/{uid}", json_body={"isRead": bool(is_read)}
        )
        return True

    async def async_delete_message(
        self, uid: str, *, folder: str = DEFAULT_FOLDER
    ) -> bool:
        await self._request("DELETE", f"messages/{uid}")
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
        since_iso = (datetime.now(UTC) - timedelta(days=max(since_days, 1))).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        params: dict[str, Any] = {
            "$top": max(limit, 1),
            "$select": "id,subject,from,receivedDateTime,bodyPreview,isRead,hasAttachments",
        }
        headers: dict[str, str] = {}
        search_terms: list[str] = []
        if query.strip():
            search_terms.append(query.strip())
        if preset and preset.lower() in SEARCH_PRESETS:
            joined = " OR ".join(SEARCH_PRESETS[preset.lower()])
            search_terms.append(f"({joined})")
        if search_terms:
            params["$search"] = f'"{" ".join(search_terms)}"'
            headers["ConsistencyLevel"] = "eventual"
        else:
            params["$filter"] = f"receivedDateTime ge {since_iso}"
            params["$orderby"] = "receivedDateTime desc"
        data = await self._request(
            "GET", "messages", params=params, headers=headers or None
        )
        return [self._to_summary(m, folder) for m in (data.get("value") or [])]

    async def async_run_keepalive(self) -> ActivityResult:
        await self.async_test_connection()
        return ActivityResult(timestamp=datetime.now(UTC), refreshed=True)

    async def async_send_mail(
        self, *, target_email: str, subject: str, body: str
    ) -> MailSendResult:
        payload = {
            "message": {
                "subject": subject,
                "body": {"contentType": "Text", "content": body},
                "toRecipients": [{"emailAddress": {"address": target_email.strip()}}],
            }
        }
        await self._request("POST", "sendMail", json_body=payload)
        return MailSendResult(
            timestamp=datetime.now(UTC),
            target_email=target_email.strip(),
            subject=subject,
        )
