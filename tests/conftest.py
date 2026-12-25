"""Shared pytest fixtures for ha-mail-hub tests."""

from __future__ import annotations

import sys
import types
from collections.abc import Generator
from pathlib import Path
from unittest.mock import patch

import pytest

# Provide minimal hass_frontend stub when running in headless test environments.
if "hass_frontend" not in sys.modules:
    stub = types.ModuleType("hass_frontend")
    stub.where = lambda: Path(__file__).resolve().parent  # type: ignore[attr-defined]
    sys.modules["hass_frontend"] = stub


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
