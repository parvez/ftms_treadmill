"""Download diagnostics: what the treadmill offers and its latest packets."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict:
    """No address, name or route, so this is safe to share in an issue."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    return {
        "connected": coordinator.connected,
        "rssi": coordinator.rssi,
        "device_info": coordinator.device_info,
        "characteristics": coordinator.characteristics,
        "latest_packets": list(coordinator.packets),
        "readings": coordinator.data,
    }
