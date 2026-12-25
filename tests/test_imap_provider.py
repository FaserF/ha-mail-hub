"""Tests for ImapMailProvider (Gmail/Yahoo/GMX/OK.de/Custom IMAP)."""

from __future__ import annotations

import imaplib
import smtplib
from email.message import EmailMessage
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant

from custom_components.mail_hub.const import PROVIDER_OK_DE
from custom_components.mail_hub.exceptions import (
    MailAuthError,
    MailConnectionError,
    MailInteractionError,
)
from custom_components.mail_hub.providers.imap_provider import ImapMailProvider


def _raw_email(subject: str, body: str, html: str = "") -> bytes:
    msg = EmailMessage()
    msg["From"] = "billing@example.org"
    msg["To"] = "user@ok.de"
    msg["Subject"] = subject
    msg["Date"] = "Fri, 25 Dec 2026 12:00:00 +0100"
    msg.set_content(body)
    if html:
        msg.add_alternative(html, subtype="html")
    return msg.as_bytes()


def _provider(hass: HomeAssistant) -> ImapMailProvider:
    return ImapMailProvider(
        hass,
        provider_id=PROVIDER_OK_DE,
        account_id="acc1",
        account_label="OK.de Main",
        username="user@ok.de",
        password="secret",
        imap_host="imap.ok.de",
        smtp_host="smtp.ok.de",
    )


async def test_imap_fetch_get_mark_delete_search(hass: HomeAssistant) -> None:
    prov = _provider(hass)
    raw = _raw_email(
        "Rechnung 42",
        "Betrag 19,99 EUR",
        "<p>Rechnung</p><script>bad()</script>",
    )

    mock_imap = MagicMock()
    mock_imap.uid.side_effect = [
        ("OK", [b"101"]),  # fetch_unread SEARCH
        ("OK", [(b"101 (BODY[])", raw)]),  # fetch_unread FETCH
        ("OK", [(b"101 (BODY[])", raw)]),  # get_message FETCH
        ("OK", [b""]),  # mark_read STORE
        ("OK", [b""]),  # delete STORE
        ("OK", [b"101"]),  # search SEARCH
        ("OK", [(b"101 (BODY[])", raw)]),  # search FETCH
    ]

    with patch(
        "custom_components.mail_hub.providers.imap_provider.imaplib.IMAP4_SSL",
        return_value=mock_imap,
    ):
        unread = await prov.async_fetch_unread(limit=10)
        assert len(unread) == 1
        assert unread[0].uid == "101"
        assert "invoices" in unread[0].category_hints
        assert unread[0].amount_hint == "19,99 EUR"

        detail = await prov.async_get_message("101")
        assert "<script" not in detail.body_html_sanitized
        assert "<p>Rechnung</p>" in detail.body_html_sanitized

        assert await prov.async_mark_read("101", is_read=True) is True
        assert await prov.async_delete_message("101") is True
        found = await prov.async_search_messages(preset="invoices", since_days=30)
        assert len(found) == 1


async def test_imap_keepalive_send_and_errors(hass: HomeAssistant) -> None:
    prov = _provider(hass)
    mock_imap = MagicMock()
    mock_smtp = MagicMock()
    with (
        patch(
            "custom_components.mail_hub.providers.imap_provider.imaplib.IMAP4_SSL",
            return_value=mock_imap,
        ),
        patch(
            "custom_components.mail_hub.providers.imap_provider.smtplib.SMTP",
            return_value=mock_smtp,
        ),
    ):
        assert await prov.async_test_connection() is True
        ka = await prov.async_run_keepalive()
        assert ka.refreshed is True
        res = await prov.async_send_mail(
            target_email="to@example.org", subject="Hi", body="Hello"
        )
        assert res.subject == "Hi"
        mock_smtp.send_message.assert_called_once()

    with (
        patch(
            "custom_components.mail_hub.providers.imap_provider.imaplib.IMAP4_SSL",
            side_effect=imaplib.IMAP4.error("bad"),
        ),
        pytest.raises(MailAuthError),
    ):
        await prov.async_fetch_unread()

    with (
        patch(
            "custom_components.mail_hub.providers.imap_provider.imaplib.IMAP4_SSL",
            side_effect=OSError("down"),
        ),
        pytest.raises(MailConnectionError),
    ):
        await prov.async_fetch_unread()

    err_smtp = MagicMock()
    err_smtp.send_message.side_effect = smtplib.SMTPException("fail")
    with (
        patch(
            "custom_components.mail_hub.providers.imap_provider.smtplib.SMTP",
            return_value=err_smtp,
        ),
        pytest.raises(MailInteractionError),
    ):
        await prov.async_send_mail(target_email="a@b.de", subject="s", body="b")
