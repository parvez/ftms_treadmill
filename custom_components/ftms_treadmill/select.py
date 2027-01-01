"""A select entity to switch between stored routes."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import route as route_builder
from .const import DOMAIN
from .entity import TreadmillEntity
from .route import HOME_LOOP


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([TreadmillRouteSelect(coordinator, entry)])


class TreadmillRouteSelect(TreadmillEntity, SelectEntity):
    _attr_name = "Route"
    _attr_icon = "mdi:map-marker-path"

    def __init__(self, coordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "route_select")
        self.entry = entry

    @property
    def options(self) -> list[str]:
        return [HOME_LOOP, *self.coordinator.route_store.names()]

    @property
    def current_option(self) -> str:
        active = self.coordinator.route_store.active()
        return active["name"] if active else HOME_LOOP

    async def async_select_option(self, option: str) -> None:
        store = self.coordinator.route_store
        record = None if option == HOME_LOOP else store.by_name(option)
        store.set_active(record["id"] if record else None)
        await store.async_save()
        self.coordinator.route = await self.hass.async_add_executor_job(
            route_builder.build_active, self.hass, self.entry, store
        )
        self.coordinator.async_notify()
