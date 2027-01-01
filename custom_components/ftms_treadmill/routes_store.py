"""Persistent store of named routes for one config entry.

Each route: {"id": str, "name": str, "source": "upload|url|loop", "points": [[lat,lon], ...]}.
active_id is the selected route, or None for the generated Home loop.
"""
from __future__ import annotations

import uuid

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN

STORAGE_VERSION = 1


class RouteStore:
    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self.hass = hass
        self._store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.routes")
        self.routes: list[dict] = []
        self.active_id: str | None = None

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.routes = data.get("routes", [])
        self.active_id = data.get("active")

    async def async_save(self) -> None:
        await self._store.async_save({"routes": self.routes, "active": self.active_id})

    def add(self, name: str, points: list, source: str) -> str:
        name = self._unique_name(name)
        route_id = uuid.uuid4().hex[:8]
        self.routes.append({"id": route_id, "name": name, "source": source, "points": points})
        self.active_id = route_id
        return route_id

    def remove(self, route_id: str) -> None:
        self.routes = [r for r in self.routes if r["id"] != route_id]
        if self.active_id == route_id:
            self.active_id = self.routes[0]["id"] if self.routes else None

    def set_active(self, route_id: str | None) -> None:
        if route_id is None or any(r["id"] == route_id for r in self.routes):
            self.active_id = route_id

    def active(self) -> dict | None:
        return next((r for r in self.routes if r["id"] == self.active_id), None)

    def by_name(self, name: str) -> dict | None:
        return next((r for r in self.routes if r["name"] == name), None)

    def names(self) -> list[str]:
        return [r["name"] for r in self.routes]

    def _unique_name(self, name: str) -> str:
        name = (name or "Route").strip() or "Route"
        existing = set(self.names())
        if name not in existing:
            return name
        i = 2
        while f"{name} {i}" in existing:
            i += 1
        return f"{name} {i}"
