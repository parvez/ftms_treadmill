"""FTMS Treadmill integration: read live treadmill data over Bluetooth."""
from __future__ import annotations

import os

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from . import route as route_builder
from .const import DOMAIN
from .coordinator import TreadmillCoordinator
from .routes_store import RouteStore

CARD_VERSION = "2"  # raise this whenever the card file changes
CARD_URL = f"/{DOMAIN}/ftms-treadmill-card.js"

PLATFORMS = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.SWITCH,
    Platform.SELECT,
    Platform.DEVICE_TRACKER,
]


async def _register_card(hass: HomeAssistant) -> None:
    """Serve the dashboard cards from the integration and load them."""
    if hass.data.get(f"{DOMAIN}_card_registered"):
        return
    hass.data[f"{DOMAIN}_card_registered"] = True
    frontend_dir = os.path.join(os.path.dirname(__file__), "frontend")
    await hass.http.async_register_static_paths(
        [StaticPathConfig(f"/{DOMAIN}", frontend_dir, False)]
    )
    add_extra_js_url(hass, f"{CARD_URL}?v={CARD_VERSION}")


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    await _register_card(hass)
    coordinator = TreadmillCoordinator(
        hass, entry.data["address"], entry.data.get("name", entry.title)
    )
    await _load_route(hass, entry, coordinator)
    # Do not connect on load. The treadmill stays free for its own app until
    # the Connection switch is turned on.
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_apply_options))
    return True


async def _load_route(
    hass: HomeAssistant, entry: ConfigEntry, coordinator: TreadmillCoordinator
) -> None:
    store = RouteStore(hass, entry.entry_id)
    await store.async_load()
    coordinator.route_store = store
    # A long GPX has many points to measure, so keep it off the event loop.
    coordinator.route = await hass.async_add_executor_job(
        route_builder.build_active, hass, entry, store
    )


async def _apply_options(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Swap in the new route without dropping the Bluetooth connection."""
    coordinator: TreadmillCoordinator = hass.data[DOMAIN][entry.entry_id]
    await _load_route(hass, entry, coordinator)
    coordinator.async_notify()


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        coordinator: TreadmillCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.async_disconnect()
    return unloaded
