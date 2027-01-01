"""What every entity of this integration shares."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .coordinator import TreadmillCoordinator


class TreadmillEntity(Entity):
    """Belongs to the treadmill device and updates when new data arrives."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, coordinator: TreadmillCoordinator, entry: ConfigEntry, key: str) -> None:
        self.coordinator = coordinator
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        info = coordinator.device_info
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_BLUETOOTH, coordinator.address)},
            identifiers={(DOMAIN, entry.unique_id)},
            name=coordinator.name,
            model=info.get("model", "Treadmill"),
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.coordinator.async_add_listener(self._handle_update))

    def _handle_update(self) -> None:
        self.async_write_ha_state()
