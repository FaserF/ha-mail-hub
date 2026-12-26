"""Sensor platform for Mail Hub accounts."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_PROVIDER, DOMAIN
from .coordinator import MailAccountCoordinator
from .providers.base import get_provider_spec


def build_device_info(entry: ConfigEntry) -> DeviceInfo:
    """Build shared DeviceInfo for a Mail Hub account entry."""
    spec = get_provider_spec(entry.data.get(CONF_PROVIDER))
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer="Mail Hub",
        model=spec.device_model,
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: MailAccountCoordinator = entry.runtime_data
    entities: list[SensorEntity] = [
        MailUnreadCountSensor(coordinator, entry),
        MailStatusSensor(coordinator, entry),
    ]
    if coordinator.keepalive_enabled:
        entities.append(MailLastKeepaliveSensor(coordinator, entry))
    async_add_entities(entities)


class _BaseMailSensor(CoordinatorEntity[MailAccountCoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: MailAccountCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_device_info = build_device_info(entry)


class MailUnreadCountSensor(_BaseMailSensor):
    _attr_translation_key = "unread_count"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:email-badge"
    _unrecorded_attributes = frozenset({"latest_subject", "latest_sender"})

    def __init__(self, coordinator: MailAccountCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_unread_count"

    @property
    def native_value(self) -> int:
        return self.coordinator.state.unread_count

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        st = self.coordinator.state
        latest = st.messages[0] if st.messages else None
        return {
            "provider": self.coordinator.provider_id,
            "latest_subject": latest.subject if latest else None,
            "latest_sender": latest.sender if latest else None,
            "last_sync": st.last_sync.isoformat() if st.last_sync else None,
        }


class MailStatusSensor(_BaseMailSensor):
    _attr_translation_key = "status"
    _attr_icon = "mdi:email-sync"

    def __init__(self, coordinator: MailAccountCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_status"

    @property
    def native_value(self) -> str:
        return self.coordinator.state.status

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        st = self.coordinator.state
        return {
            "provider": self.coordinator.provider_id,
            "last_error": st.last_error,
            "scan_interval_minutes": self.coordinator.scan_interval_minutes,
        }


class MailLastKeepaliveSensor(_BaseMailSensor):
    _attr_translation_key = "last_keepalive"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:shield-check"

    def __init__(self, coordinator: MailAccountCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_last_keepalive"

    @property
    def native_value(self) -> datetime | None:
        return self.coordinator.state.keepalive.last_activity

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        ka = self.coordinator.state.keepalive
        return {
            "active_days_this_month": ka.active_days_this_month,
            "monthly_target_days": ka.monthly_target_days,
            "last_mail_sent": (
                ka.last_mail_sent.isoformat() if ka.last_mail_sent else None
            ),
            "last_subject": ka.last_subject,
        }
