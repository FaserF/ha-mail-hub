"""Button platform for GMX Mail Keepalive."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import GmxKeepaliveCoordinator
from .sensor import build_device_info


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up GMX Mail Keepalive button entities."""
    coordinator: GmxKeepaliveCoordinator = entry.runtime_data
    async_add_entities([GmxRunNowButton(coordinator, entry)])


class GmxRunNowButton(CoordinatorEntity[GmxKeepaliveCoordinator], ButtonEntity):
    """Button triggering an immediate activity run (and mail if enabled)."""

    _attr_has_entity_name = True
    _attr_translation_key = "run_now"
    _attr_icon = "mdi:play-circle"

    def __init__(
        self, coordinator: GmxKeepaliveCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_run_now"
        self._attr_device_info = build_device_info(entry)

    async def async_press(self) -> None:
        """Execute an immediate keepalive run respecting anti-spam cooldown."""
        await self.coordinator.async_run_now()
