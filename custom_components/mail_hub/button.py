"""Button platform for Mail Hub accounts."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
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
    entities: list[ButtonEntity] = [MailSyncNowButton(coordinator, entry)]
    if coordinator.keepalive_enabled:
        entities.append(MailRunKeepaliveButton(coordinator, entry))
    async_add_entities(entities)


class MailSyncNowButton(CoordinatorEntity[MailAccountCoordinator], ButtonEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "sync_now"
    _attr_icon = "mdi:refresh"

    def __init__(self, coordinator: MailAccountCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_sync_now"
        self._attr_device_info = build_device_info(entry)

    async def async_press(self) -> None:
        await self.coordinator.async_refresh()


class MailRunKeepaliveButton(CoordinatorEntity[MailAccountCoordinator], ButtonEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "run_keepalive"
    _attr_icon = "mdi:shield-refresh"

    def __init__(self, coordinator: MailAccountCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_run_keepalive"
        self._attr_device_info = build_device_info(entry)

    async def async_press(self) -> None:
        await self.coordinator.async_run_keepalive()
