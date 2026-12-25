"""Binary sensor platform for Mail Hub accounts."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import MailAccountCoordinator
from .sensor import build_device_info


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: MailAccountCoordinator = entry.runtime_data
    async_add_entities([MailAuthRequiredBinarySensor(coordinator, entry)])


class MailAuthRequiredBinarySensor(
    CoordinatorEntity[MailAccountCoordinator], BinarySensorEntity
):
    _attr_has_entity_name = True
    _attr_translation_key = "auth_required"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_icon = "mdi:account-alert"

    def __init__(self, coordinator: MailAccountCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_auth_required"
        self._attr_device_info = build_device_info(entry)

    @property
    def is_on(self) -> bool:
        return self.coordinator.state.auth_required
