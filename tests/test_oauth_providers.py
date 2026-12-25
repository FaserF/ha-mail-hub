"""Tests for GmailOAuthProvider and ExchangeGraphProvider."""

from __future__ import annotations

import base64
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.core import HomeAssistant

from custom_components.mail_hub.exceptions import MailAuthError
from custom_components.mail_hub.providers.exchange_graph import ExchangeGraphProvider
from custom_components.mail_hub.providers.gmail_oauth import GmailOAuthProvider


def _mock_resp(status: int, payload: dict):
    resp = MagicMock()
    resp.status = status
    resp.json = AsyncMock(return_value=payload)
    return resp


async def test_gmail_oauth_provider_flow(hass: HomeAssistant) -> None:
    oauth = MagicMock()
    encoded_body = base64.urlsafe_b64encode(b"Invoice 12,50 EUR").decode("ascii")
    oauth.async_request = AsyncMock(
        side_effect=[
            _mock_resp(200, {"emailAddress": "me@gmail.com"}),
            _mock_resp(200, {"messages": [{"id": "m1"}]}),
            _mock_resp(
                200,
                {
                    "id": "m1",
                    "labelIds": ["UNREAD"],
                    "snippet": "Invoice 12,50 EUR",
                    "payload": {
                        "headers": [
                            {"name": "Subject", "value": "Your Invoice"},
                            {"name": "From", "value": "shop@example.org"},
                            {
                                "name": "Date",
                                "value": "Fri, 25 Dec 2026 10:00:00 +0000",
                            },
                        ]
                    },
                },
            ),
            _mock_resp(
                200,
                {
                    "id": "m1",
                    "labelIds": ["UNREAD"],
                    "payload": {
                        "mimeType": "text/plain",
                        "headers": [{"name": "Subject", "value": "Your Invoice"}],
                        "body": {"data": encoded_body},
                    },
                },
            ),
            _mock_resp(200, {}),
            _mock_resp(200, {}),
            _mock_resp(200, {"id": "sent1"}),
            _mock_resp(401, {}),
        ]
    )
    prov = GmailOAuthProvider(
        hass, account_id="g1", account_label="Gmail", oauth_session=oauth
    )
    assert await prov.async_test_connection() is True
    unread = await prov.async_fetch_unread()
    assert len(unread) == 1
    assert "invoices" in unread[0].category_hints
    detail = await prov.async_get_message("m1")
    assert "Invoice 12,50 EUR" in detail.body_text
    assert await prov.async_mark_read("m1", is_read=True) is True
    assert await prov.async_delete_message("m1") is True
    res = await prov.async_send_mail(
        target_email="to@example.org", subject="Hi", body="Test"
    )
    assert res.subject == "Hi"
    with pytest.raises(MailAuthError):
        await prov.async_test_connection()


async def test_exchange_graph_provider_flow(hass: HomeAssistant) -> None:
    oauth = MagicMock()
    oauth.async_request = AsyncMock(
        side_effect=[
            _mock_resp(200, {"id": "u1", "mail": "me@example.org"}),
            _mock_resp(
                200,
                {
                    "value": [
                        {
                            "id": "e1",
                            "subject": "Order #998877",
                            "from": {
                                "emailAddress": {
                                    "name": "Store",
                                    "address": "store@example.org",
                                }
                            },
                            "receivedDateTime": "2026-12-25T10:00:00Z",
                            "bodyPreview": "Total 29.90 EUR",
                            "isRead": False,
                            "hasAttachments": True,
                        }
                    ]
                },
            ),
            _mock_resp(
                200,
                {
                    "id": "e1",
                    "subject": "Order #998877",
                    "from": {"emailAddress": {"address": "store@example.org"}},
                    "toRecipients": [{"emailAddress": {"address": "me@example.org"}}],
                    "body": {
                        "contentType": "html",
                        "content": "<p>Order</p><script>x()</script>",
                    },
                    "isRead": False,
                },
            ),
            _mock_resp(200, {}),
            _mock_resp(204, {}),
            _mock_resp(200, {"value": []}),
            _mock_resp(202, {}),
        ]
    )
    prov = ExchangeGraphProvider(
        hass, account_id="ex1", account_label="Exchange", oauth_session=oauth
    )
    assert await prov.async_test_connection() is True
    unread = await prov.async_fetch_unread()
    assert len(unread) == 1
    assert "orders" in unread[0].category_hints
    detail = await prov.async_get_message("e1")
    assert "<script" not in detail.body_html_sanitized
    assert await prov.async_mark_read("e1", is_read=True) is True
    assert await prov.async_delete_message("e1") is True
    assert await prov.async_search_messages(preset="invoices") == []
    res = await prov.async_send_mail(
        target_email="to@example.org", subject="S", body="B"
    )
    assert res.target_email == "to@example.org"
