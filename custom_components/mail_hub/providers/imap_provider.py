"""Unified stdlib IMAP/SMTP provider for Gmail, Yahoo, GMX, OK.de, and Custom IMAP."""

from __future__ import annotations

import asyncio
import email
import imaplib
import logging
import smtplib
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage, Message
from typing import TYPE_CHECKING

from ..const import (
    DEFAULT_FOLDER,
    DEFAULT_IMAP_PORT,
    DEFAULT_SMTP_PORT,
    NETWORK_TIMEOUT_SECONDS,
    SEARCH_PRESETS,
)
from ..exceptions import (
    MailAuthError,
    MailConnectionError,
    MailInteractionError,
    MailNotFoundError,
)
from ..models import (
    ActivityResult,
    MailMessageDetail,
    MailMessageSummary,
    MailSendResult,
)
from ..sanitizer import (
    classify_message_hints,
    decode_mime_header,
    make_snippet,
    sanitize_html,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from ..adb_client import GmxAdbClient

_LOGGER = logging.getLogger(__name__)


def _extract_bodies(msg: Message) -> tuple[str, str, bool]:
    """Extract (plain_text, raw_html, has_attachments) from a parsed email.Message."""
    text_parts: list[str] = []
    html_parts: list[str] = []
    has_attachments = False

    for part in msg.walk():
        disp = str(part.get("Content-Disposition") or "").lower()
        if "attachment" in disp:
            has_attachments = True
            continue
        if part.is_multipart():
            continue
        ctype = part.get_content_type()
        payload = part.get_payload(decode=True)
        if not payload:
            continue
        charset = part.get_content_charset() or "utf-8"
        try:
            decoded = payload.decode(charset, errors="replace")
        except (LookupError, UnicodeDecodeError):
            decoded = payload.decode("utf-8", errors="replace")
        if ctype == "text/plain":
            text_parts.append(decoded)
        elif ctype == "text/html":
            html_parts.append(decoded)

    return "\n".join(text_parts), "\n".join(html_parts), has_attachments


class ImapMailProvider:
    """Stdlib IMAP4_SSL + SMTP STARTTLS provider with optional GMX ADB keepalive."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        provider_id: str,
        account_id: str,
        account_label: str,
        username: str,
        password: str,
        imap_host: str,
        imap_port: int = DEFAULT_IMAP_PORT,
        smtp_host: str = "",
        smtp_port: int = DEFAULT_SMTP_PORT,
        default_folder: str = DEFAULT_FOLDER,
        timeout: int = NETWORK_TIMEOUT_SECONDS,
        adb_client: GmxAdbClient | None = None,
    ) -> None:
        self._hass = hass
        self.provider_id = provider_id
        self.account_id = account_id
        self.account_label = account_label
        self._username = username.strip()
        self._password = password
        self._imap_host = imap_host.strip()
        self._imap_port = int(imap_port)
        self._smtp_host = smtp_host.strip()
        self._smtp_port = int(smtp_port)
        self._default_folder = default_folder.strip() or DEFAULT_FOLDER
        self._timeout = timeout
        self._adb_client = adb_client
        self._lock = asyncio.Lock()

    @property
    def target_label(self) -> str:
        return f"{self._imap_host}:{self._imap_port}"

    def _open_imap(self, folder: str, *, readonly: bool = True) -> imaplib.IMAP4_SSL:
        try:
            client = imaplib.IMAP4_SSL(
                self._imap_host, self._imap_port, timeout=self._timeout
            )
            client.login(self._username, self._password)
            client.select(folder or self._default_folder, readonly=readonly)
            return client
        except imaplib.IMAP4.error as err:
            raise MailAuthError(
                f"IMAP authentication failed for {self.target_label}"
            ) from err
        except OSError as err:
            raise MailConnectionError(
                f"Failed to connect to IMAP server {self.target_label}"
            ) from err

    @staticmethod
    def _close_imap(client: imaplib.IMAP4_SSL | None) -> None:
        if client is None:
            return
        try:
            client.logout()
        except (imaplib.IMAP4.error, OSError):
            _LOGGER.debug("Ignoring IMAP logout error")

    def _fetch_bytes_for_uid(
        self, client: imaplib.IMAP4_SSL, uid: str, spec: str
    ) -> bytes | None:
        typ, data = client.uid("FETCH", uid, spec)
        if typ != "OK" or not data:
            return None
        for item in data:
            if (
                isinstance(item, tuple)
                and len(item) >= 2
                and isinstance(item[1], bytes)
            ):
                return item[1]
        return None

    def _parse_summary(
        self, uid: str, raw: bytes, folder: str, *, is_unread: bool
    ) -> MailMessageSummary:
        msg = email.message_from_bytes(raw)
        subject = decode_mime_header(msg.get("Subject")) or "(no subject)"
        sender = decode_mime_header(msg.get("From"))
        date_str = decode_mime_header(msg.get("Date"))
        plain, raw_html, has_att = _extract_bodies(msg)
        snippet = make_snippet(plain, raw_html)
        hints, amount_hint, order_hint = classify_message_hints(
            subject, sender, snippet
        )
        return MailMessageSummary(
            uid=uid,
            account_id=self.account_id,
            account_label=self.account_label,
            provider=self.provider_id,
            subject=subject,
            sender=sender,
            date=date_str,
            snippet=snippet,
            is_unread=is_unread,
            has_attachments=has_att,
            folder=folder,
            category_hints=hints,
            amount_hint=amount_hint,
            order_hint=order_hint,
        )

    def _test_connection_sync(self) -> bool:
        client = self._open_imap(self._default_folder, readonly=True)
        try:
            client.noop()
            return True
        finally:
            self._close_imap(client)

    def _fetch_unread_sync(self, limit: int, folder: str) -> list[MailMessageSummary]:
        target_folder = folder or self._default_folder
        client = self._open_imap(target_folder, readonly=True)
        try:
            typ, data = client.uid("SEARCH", None, "UNSEEN")
            if typ != "OK" or not data or not data[0]:
                return []
            uids = data[0].decode("ascii", errors="ignore").split()
            selected = list(reversed(uids[-max(limit, 1) :]))
            items: list[MailMessageSummary] = []
            for uid in selected:
                raw = self._fetch_bytes_for_uid(client, uid, "(BODY.PEEK[])")
                if raw is None:
                    continue
                items.append(
                    self._parse_summary(uid, raw, target_folder, is_unread=True)
                )
            return items
        finally:
            self._close_imap(client)

    def _get_message_sync(self, uid: str, folder: str) -> MailMessageDetail:
        target_folder = folder or self._default_folder
        client = self._open_imap(target_folder, readonly=True)
        try:
            raw = self._fetch_bytes_for_uid(client, uid, "(BODY.PEEK[])")
            if raw is None:
                raise MailNotFoundError(f"Message UID {uid} not found")
            msg = email.message_from_bytes(raw)
            subject = decode_mime_header(msg.get("Subject")) or "(no subject)"
            sender = decode_mime_header(msg.get("From"))
            plain, raw_html, has_att = _extract_bodies(msg)
            snippet = make_snippet(plain, raw_html)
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
                date=decode_mime_header(msg.get("Date")),
                to=decode_mime_header(msg.get("To")),
                cc=decode_mime_header(msg.get("Cc")),
                snippet=snippet,
                is_unread=True,
                has_attachments=has_att,
                folder=target_folder,
                body_text=plain,
                body_html_sanitized=sanitize_html(raw_html),
                category_hints=hints,
                amount_hint=amount_hint,
                order_hint=order_hint,
            )
        finally:
            self._close_imap(client)

    def _mark_read_sync(self, uid: str, is_read: bool, folder: str) -> bool:
        client = self._open_imap(folder or self._default_folder, readonly=False)
        try:
            op = "+FLAGS" if is_read else "-FLAGS"
            typ, _ = client.uid("STORE", uid, op, r"(\Seen)")
            return typ == "OK"
        finally:
            self._close_imap(client)

    def _delete_sync(self, uid: str, folder: str) -> bool:
        client = self._open_imap(folder or self._default_folder, readonly=False)
        try:
            typ, _ = client.uid("STORE", uid, "+FLAGS", r"(\Deleted)")
            client.expunge()
            return typ == "OK"
        finally:
            self._close_imap(client)

    def _search_sync(
        self, query: str, preset: str, since_days: int, limit: int, folder: str
    ) -> list[MailMessageSummary]:
        target_folder = folder or self._default_folder
        client = self._open_imap(target_folder, readonly=True)
        try:
            since_date = (
                datetime.now(UTC) - timedelta(days=max(since_days, 1))
            ).strftime("%d-%b-%Y")
            typ, data = client.uid("SEARCH", None, "SINCE", since_date)
            if typ != "OK" or not data or not data[0]:
                return []
            uids = data[0].decode("ascii", errors="ignore").split()
            terms = [t.lower() for t in (query or "").split() if t.strip()]
            preset_words = SEARCH_PRESETS.get(preset.lower(), ()) if preset else ()
            results: list[MailMessageSummary] = []
            for uid in reversed(uids[-max(limit * 4, 100) :]):
                raw = self._fetch_bytes_for_uid(client, uid, "(BODY.PEEK[])")
                if raw is None:
                    continue
                summary = self._parse_summary(uid, raw, target_folder, is_unread=False)
                haystack = (
                    f"{summary.subject} {summary.sender} {summary.snippet}".lower()
                )
                if terms and not all(t in haystack for t in terms):
                    continue
                if preset_words and not any(w in haystack for w in preset_words):
                    continue
                results.append(summary)
                if len(results) >= limit:
                    break
            return results
        finally:
            self._close_imap(client)

    def _smtp_send_sync(self, target_email: str, subject: str, body: str) -> None:
        if not self._smtp_host:
            raise MailInteractionError("SMTP host is not configured for this account")
        server: smtplib.SMTP | None = None
        try:
            server = smtplib.SMTP(
                self._smtp_host, self._smtp_port, timeout=self._timeout
            )
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(self._username, self._password)
            msg = EmailMessage()
            msg["From"] = self._username
            msg["To"] = target_email.strip()
            msg["Subject"] = subject
            msg.set_content(body, charset="utf-8")
            server.send_message(msg)
        except smtplib.SMTPAuthenticationError as err:
            raise MailAuthError(f"SMTP auth failed for {self._smtp_host}") from err
        except smtplib.SMTPConnectError as err:
            raise MailConnectionError(
                f"Failed to reach SMTP server {self._smtp_host}:{self._smtp_port}"
            ) from err
        except smtplib.SMTPException as err:
            raise MailInteractionError(f"SMTP send failed: {err}") from err
        except OSError as err:
            raise MailConnectionError(
                f"Failed to reach SMTP server {self._smtp_host}:{self._smtp_port}"
            ) from err
        finally:
            if server is not None:
                try:
                    server.quit()
                except (smtplib.SMTPException, OSError):
                    _LOGGER.debug("Ignoring SMTP quit error")

    async def async_test_connection(self) -> bool:
        async with self._lock:
            return await self._hass.async_add_executor_job(self._test_connection_sync)

    async def async_fetch_unread(
        self, *, limit: int = 50, folder: str = DEFAULT_FOLDER
    ) -> list[MailMessageSummary]:
        async with self._lock:
            return await self._hass.async_add_executor_job(
                self._fetch_unread_sync, limit, folder
            )

    async def async_get_message(
        self, uid: str, *, folder: str = DEFAULT_FOLDER
    ) -> MailMessageDetail:
        async with self._lock:
            return await self._hass.async_add_executor_job(
                self._get_message_sync, uid, folder
            )

    async def async_mark_read(
        self, uid: str, *, is_read: bool = True, folder: str = DEFAULT_FOLDER
    ) -> bool:
        async with self._lock:
            return await self._hass.async_add_executor_job(
                self._mark_read_sync, uid, is_read, folder
            )

    async def async_delete_message(
        self, uid: str, *, folder: str = DEFAULT_FOLDER
    ) -> bool:
        async with self._lock:
            return await self._hass.async_add_executor_job(
                self._delete_sync, uid, folder
            )

    async def async_search_messages(
        self,
        *,
        query: str = "",
        preset: str = "",
        since_days: int = 30,
        limit: int = 50,
        folder: str = DEFAULT_FOLDER,
    ) -> list[MailMessageSummary]:
        async with self._lock:
            return await self._hass.async_add_executor_job(
                self._search_sync, query, preset, since_days, limit, folder
            )

    async def async_run_keepalive(self) -> ActivityResult:
        if self._adb_client is not None:
            return await self._adb_client.async_run_activity()
        async with self._lock:
            await self._hass.async_add_executor_job(self._test_connection_sync)
            return ActivityResult(timestamp=datetime.now(UTC), refreshed=True)

    async def async_send_mail(
        self, *, target_email: str, subject: str, body: str
    ) -> MailSendResult:
        if self._adb_client is not None:
            return await self._adb_client.async_send_keepalive_mail(
                target_email=target_email, subject=subject, body=body
            )
        async with self._lock:
            await self._hass.async_add_executor_job(
                self._smtp_send_sync, target_email, subject, body
            )
            return MailSendResult(
                timestamp=datetime.now(UTC),
                target_email=target_email.strip(),
                subject=subject,
            )
