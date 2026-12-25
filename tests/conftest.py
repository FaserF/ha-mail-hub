"""Shared pytest fixtures for ha-gmx-keepalive tests."""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable custom integrations defined in the workspace."""
    return enable_custom_integrations


@pytest.fixture(autouse=True, scope="session")
def mock_bluetooth_adapters() -> Generator[None]:
    """Compatibility shim for habluetooth>=10 (recover_adapter renamed)."""
    with (
        patch("habluetooth.channels.bluez.MGMTBluetoothCtl.setup", return_value=False),
        patch("habluetooth.util.recover_adapter_with_result", create=True),
        patch("habluetooth.util.recover_adapter", create=True),
    ):
        yield
