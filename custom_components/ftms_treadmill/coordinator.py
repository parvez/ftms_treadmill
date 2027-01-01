"""Keeps a live connection to the treadmill: connect, listen, reconnect.

Read-only on purpose. It subscribes to the treadmill's data and never writes to
the control point, so Home Assistant can't start, stop or speed up the belt.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections import deque
from collections.abc import Callable

from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr

from . import codec
from .const import DOMAIN, QUIET_SECONDS, RECONNECT_SECONDS

_LOGGER = logging.getLogger(__name__)


class TreadmillCoordinator:
    """Owns the Bluetooth link and the latest readings; pushes updates to entities."""

    def __init__(self, hass: HomeAssistant, address: str, name: str) -> None:
        self.hass = hass
        self.address = address
        self.name = name
        self.session = codec.Session()
        self.device_info: dict[str, str] = {}
        self.route: dict | None = None  # see route.build_active
        self.route_store = None  # RouteStore, set at setup
        self.connected = False
        self.rssi: int | None = None
        # For diagnostics: what the treadmill offers and its latest packets.
        self.characteristics: list[dict] = []
        self.packets: deque[str] = deque(maxlen=20)
        self._listeners: list[Callable[[], None]] = []
        self._task: asyncio.Task | None = None
        self._running = False
        self._last_data = 0.0

    @property
    def data(self) -> dict:
        return self.session.data

    @property
    def distance_miles(self) -> float:
        """Miles this session, for the position on the route."""
        return (self.data.get("distance") or 0.0) / 1.609344

    @callback
    def async_add_listener(self, update_callback: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(update_callback)

        def remove() -> None:
            self._listeners.remove(update_callback)

        return remove

    @callback
    def async_notify(self) -> None:
        for update_callback in list(self._listeners):
            update_callback()

    @callback
    def _set_connected(self, state: bool) -> None:
        if self.connected != state:
            self.connected = state
            self.async_notify()

    @property
    def wanted(self) -> bool:
        """True when the user wants the treadmill connected (the switch is on)."""
        return self._running

    @callback
    def async_connect(self) -> None:
        """Start connecting and stay connected (reconnecting if dropped)."""
        if self._running:
            return
        self._running = True
        self.session.reset()
        self._task = self.hass.async_create_background_task(
            self._run(), f"{DOMAIN} {self.address}"
        )
        self.async_notify()

    async def async_disconnect(self) -> None:
        """Disconnect and stay disconnected until asked again.

        Waits for the link to actually drop, so the treadmill is free for its
        own app before this returns.
        """
        self._running = False
        task, self._task = self._task, None
        if task:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self.session.quiet()
        self.connected = False
        self.async_notify()

    async def _run(self) -> None:
        while self._running:
            try:
                await self._connect_and_listen()
            except Exception as err:  # noqa: BLE001 - keep the loop alive and retry
                _LOGGER.debug("Treadmill connection ended: %s", err)
            self.session.quiet()
            self._set_connected(False)
            await asyncio.sleep(RECONNECT_SECONDS)

    async def _connect_and_listen(self) -> None:
        ble_device = bluetooth.async_ble_device_from_address(
            self.hass, self.address, connectable=True
        )
        if ble_device is None:
            _LOGGER.debug("Treadmill %s not in range yet", self.address)
            return
        service_info = bluetooth.async_last_service_info(
            self.hass, self.address, connectable=True
        )
        self.rssi = service_info.rssi if service_info else None

        disconnected = asyncio.Event()
        client = await establish_connection(
            BleakClientWithServiceCache,
            ble_device,
            self.name,
            disconnected_callback=lambda _client: disconnected.set(),
        )
        try:
            self.characteristics = [
                {"service": service.uuid, "uuid": char.uuid, "properties": list(char.properties)}
                for service in client.services
                for char in service.characteristics
            ]
            if client.services.get_characteristic(codec.TREADMILL_DATA_UUID) is None:
                _LOGGER.warning(
                    "%s has no standard treadmill data, so it can't be read", self.name
                )
                return
            await self._read_device_info(client)
            self._last_data = time.monotonic()
            await client.start_notify(codec.TREADMILL_DATA_UUID, self._handle_notify)
            self._set_connected(True)
            while not disconnected.is_set():
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(disconnected.wait(), QUIET_SECONDS / 2)
                if time.monotonic() - self._last_data > QUIET_SECONDS and self.session.quiet():
                    self.async_notify()
        finally:
            with contextlib.suppress(Exception):
                await client.disconnect()

    async def _read_device_info(self, client) -> None:
        """Fill in maker, model and versions. Optional, so failures are ignored."""
        if self.device_info:
            return
        for key, uuid in codec.DEVICE_INFO_UUIDS.items():
            if client.services.get_characteristic(uuid) is None:
                continue
            with contextlib.suppress(Exception):
                if text := codec.clean_text(await client.read_gatt_char(uuid)):
                    self.device_info[key] = text
        registry = dr.async_get(self.hass)
        device = registry.async_get_device(connections={(dr.CONNECTION_BLUETOOTH, self.address)})
        if device and self.device_info:
            registry.async_update_device(device.id, **self.device_info)

    @callback
    def _handle_notify(self, _sender, raw: bytearray) -> None:
        data = bytes(raw)
        now = time.monotonic()
        self._last_data = now
        self.packets.append(data.hex())
        frame = codec.parse(data)
        if frame is None:
            _LOGGER.debug("Unreadable treadmill packet: %s", data.hex())
            return
        self.session.apply(frame, now)
        self.async_notify()
