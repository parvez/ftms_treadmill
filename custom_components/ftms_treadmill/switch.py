"""A switch to connect to / disconnect from the treadmill on demand."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import TreadmillEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([TreadmillConnectionSwitch(coordinator, entry, "connection")])


class TreadmillConnectionSwitch(TreadmillEntity, SwitchEntity):
    """The Bluetooth link only. It does not start or stop the belt."""

    _attr_name = "Connection"
    _attr_icon = "mdi:bluetooth-connect"

    @property
    def is_on(self) -> bool:
        return self.coordinator.wanted

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.coordinator.async_connect()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_disconnect()
