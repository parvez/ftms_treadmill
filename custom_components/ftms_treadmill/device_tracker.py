"""A virtual position that moves along the route as you walk, for the map.

A treadmill has no GPS. This follows the chosen route (GPX or loop) by the
distance covered this session. It is a visual, not a real location.
"""
from __future__ import annotations

import time

from homeassistant.components.device_tracker import SourceType, TrackerEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import gpx
from .const import DOMAIN
from .entity import TreadmillEntity

MAP_SECONDS = 3.0  # fewer, cleaner points on the map


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([TreadmillTracker(coordinator, entry, "position")])


class TreadmillTracker(TreadmillEntity, TrackerEntity):
    # Not "Virtual position": the Echelon Bike cards look for that name.
    _attr_name = "Walk position"
    _attr_icon = "mdi:walk"
    _attr_entity_picture = "/ftms_treadmill/marker.png"
    _last_write = 0.0

    def _position(self) -> tuple[float, float]:
        route = self.coordinator.route
        return gpx.position_at(
            route["points"],
            route["cumulative"],
            self.coordinator.distance_miles,
            route["out_and_back"],
        ) or (0.0, 0.0)

    @property
    def source_type(self) -> SourceType:
        return SourceType.GPS

    @property
    def latitude(self) -> float:
        return self._position()[0]

    @property
    def longitude(self) -> float:
        return self._position()[1]

    @property
    def location_accuracy(self) -> int:
        return 0  # no accuracy circle around the marker

    def _handle_update(self) -> None:
        now = time.monotonic()
        if now - self._last_write >= MAP_SECONDS:
            self._last_write = now
            self.async_write_ha_state()
