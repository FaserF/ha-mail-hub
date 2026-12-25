"""Sensor platform for GMX Mail Keepalive."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import GmxKeepaliveCoordinator


def build_device_info(entry: ConfigEntry) -> DeviceInfo:
    """Build shared DeviceInfo for a GMX Mail Keepalive entry."""
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer="GMX Keepalive",
        model="Android ADB App Driver",
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up GMX Mail Keepalive sensor entities."""
    coordinator: GmxKeepaliveCoordinator = entry.runtime_data
    async_add_entities(
        [
            GmxStatusSensor(coordinator, entry),
            GmxLastActivitySensor(coordinator, entry),
            GmxLastMailSentSensor(coordinator, entry),
        ]
    )


class _BaseGmxSensor(CoordinatorEntity[GmxKeepaliveCoordinator], SensorEntity):
    """Base class for GMX Mail Keepalive sensors."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: GmxKeepaliveCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_device_info = build_device_info(entry)


class GmxStatusSensor(_BaseGmxSensor):
    """Sensor reporting current keepalive run status."""

    _attr_translation_key = "status"
    _attr_icon = "mdi:email-sync"

    def __init__(
        self, coordinator: GmxKeepaliveCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_status"

    @property
    def native_value(self) -> str:
        return self.coordinator.state.status

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        state = self.coordinator.state
        return {
            "active_days_this_month": state.active_days_this_month,
            "monthly_target_days": state.monthly_target_days,
            "last_error": state.last_error,
        }


class GmxLastActivitySensor(_BaseGmxSensor):
    """Timestamp sensor for the last successful GMX Mail app activity."""

    _attr_translation_key = "last_activity"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:cellphone-check"

    def __init__(
        self, coordinator: GmxKeepaliveCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_last_activity"

    @property
    def native_value(self) -> datetime | None:
        return self.coordinator.state.last_activity

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        state = self.coordinator.state
        return {
            "active_days_this_month": state.active_days_this_month,
            "monthly_target_days": state.monthly_target_days,
            "next_scheduled_run": (
                state.next_scheduled_run.isoformat()
                if state.next_scheduled_run is not None
                else None
            ),
        }


class GmxLastMailSentSensor(_BaseGmxSensor):
    """Timestamp sensor for the last keepalive email sent via the app."""

    _attr_translation_key = "last_mail_sent"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:email-fast"

    def __init__(
        self, coordinator: GmxKeepaliveCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_last_mail_sent"

    @property
    def native_value(self) -> datetime | None:
        return self.coordinator.state.last_mail_sent

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        state = self.coordinator.state
        return {
            "next_mail_run": (
                state.next_mail_run.isoformat()
                if state.next_mail_run is not None
                else None
            ),
            "last_subject": state.last_subject,
        }
