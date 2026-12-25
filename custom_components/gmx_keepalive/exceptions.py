"""Exceptions for the GMX Mail Keepalive integration."""

from __future__ import annotations


class GmxKeepaliveError(Exception):
    """Base exception for GMX Mail Keepalive errors."""


class GmxAdbConnectionError(GmxKeepaliveError):
    """Raised when the Android device cannot be reached over TCP/ADB."""


class GmxAdbAuthError(GmxKeepaliveError):
    """Raised when the Android device rejects ADB RSA authentication."""


class GmxAppNotInstalledError(GmxKeepaliveError):
    """Raised when the configured GMX Mail package is not installed."""


class GmxLoginRequiredError(GmxKeepaliveError):
    """Raised when the GMX Mail app displays a login, 2FA, or onboarding screen."""


class GmxUiInteractionError(GmxKeepaliveError):
    """Raised when an expected UI element (e.g., Send button) cannot be found."""
