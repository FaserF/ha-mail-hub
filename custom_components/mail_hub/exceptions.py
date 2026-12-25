"""Exceptions for the Mail Hub integration."""

from __future__ import annotations


class MailHubError(Exception):
    """Base exception for Mail Hub errors."""


class MailConnectionError(MailHubError):
    """Raised on network, DNS, socket, or timeout errors."""


class MailAuthError(MailHubError):
    """Raised when credentials, OAuth tokens, or app logins are invalid."""


class MailNotFoundError(MailHubError):
    """Raised when a requested account or message UID cannot be found."""


class MailInteractionError(MailHubError):
    """Raised when a provider operation (send, UI tap, IMAP command) fails."""


class GmxAppNotInstalledError(MailHubError):
    """Raised when the GMX Mail Android package is not installed on ADB device."""


# Compatibility aliases used by adb_client.py
GmxKeepaliveError = MailHubError
GmxAdbConnectionError = MailConnectionError
GmxAdbAuthError = MailAuthError
GmxLoginRequiredError = MailAuthError
GmxUiInteractionError = MailInteractionError
