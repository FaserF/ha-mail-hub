"""Application Credentials OAuth2 definitions for Gmail and Exchange Online."""

from __future__ import annotations

from homeassistant.components.application_credentials import AuthorizationServer
from homeassistant.core import HomeAssistant

from .const import PROVIDER_EXCHANGE_GRAPH, PROVIDER_GMAIL_OAUTH

GOOGLE_AUTH_SERVER = AuthorizationServer(
    authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
    token_url="https://oauth2.googleapis.com/token",
)

MICROSOFT_AUTH_SERVER = AuthorizationServer(
    authorize_url="https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
    token_url="https://login.microsoftonline.com/common/oauth2/v2.0/token",
)

OAUTH_SCOPES: dict[str, list[str]] = {
    PROVIDER_GMAIL_OAUTH: [
        "https://www.googleapis.com/auth/gmail.modify",
        "https://www.googleapis.com/auth/gmail.send",
    ],
    PROVIDER_EXCHANGE_GRAPH: [
        "offline_access",
        "https://graph.microsoft.com/Mail.ReadWrite",
        "https://graph.microsoft.com/Mail.Send",
        "https://graph.microsoft.com/User.Read",
    ],
}


async def async_get_authorization_server(hass: HomeAssistant) -> AuthorizationServer:
    """Return default authorization server (Google OAuth2; Microsoft selected dynamically)."""
    return GOOGLE_AUTH_SERVER
