"""Standard Bluetooth fitness machine (FTMS) treadmill data: read and decode.

Pure functions, no Home Assistant imports, so this file can be unit-tested on
its own. Nothing here builds a command: the integration only ever reads.
"""
from __future__ import annotations

FTMS_SERVICE_UUID = "00001826-0000-1000-8000-00805f9b34fb"
TREADMILL_DATA_UUID = "00002acd-0000-1000-8000-00805f9b34fb"

# Device Information service, read once per connection when present.
DEVICE_INFO_UUIDS = {
    "manufacturer": "00002a29-0000-1000-8000-00805f9b34fb",
    "model": "00002a24-0000-1000-8000-00805f9b34fb",
    "sw_version": "00002a26-0000-1000-8000-00805f9b34fb",
    "hw_version": "00002a27-0000-1000-8000-00805f9b34fb",
}

TREADMILL_BIT = 0x01
SETTLE_SECONDS = 5.0  # wait this long before filling in values never sent
MAX_GAP_SECONDS = 5.0  # don't add distance or time across longer silences

# (flag bit, [(name, bytes, signed, scale, "not available" value)]) in the order
# the standard puts them in the packet. None as a name means read and ignore.
_PACE = "pace"  # one byte in the standard, two on some machines
_FIELDS = (
    (1, [("average_speed", 2, False, 0.01, None)]),  # km/h
    (2, [("distance", 3, False, 0.001, None)]),  # m -> km
    (3, [("incline", 2, True, 0.1, 0x7FFF), (None, 2, True, 1, None)]),  # %, angle
    (4, [("elevation_gain", 2, False, 0.1, None), (None, 2, False, 1, None)]),  # m
    (5, [(_PACE, 1, False, 1, None)]),
    (6, [(_PACE, 1, False, 1, None)]),
    (7, [("calories", 2, False, 1, 0xFFFF), (None, 2, False, 1, None), (None, 1, False, 1, None)]),
    (8, [("heart_rate", 1, False, 1, 0)]),
    (9, [(None, 1, False, 1, None)]),  # metabolic equivalent
    (10, [("elapsed", 2, False, 1, None)]),  # s
    (11, [(None, 2, False, 1, None)]),  # time remaining
    (12, [(None, 2, True, 1, None), (None, 2, True, 1, None)]),  # belt force, power
)


def is_treadmill(service_data: bytes | None) -> bool | None:
    """Read the machine type from the advertisement. None when it isn't given.

    Some machines send the two type bytes the wrong way round or only one of
    them, so they are combined. Every defined type fits in one byte.
    """
    if not service_data or len(service_data) < 2:
        return None
    machine_type = 0
    for value in service_data[1:3]:
        machine_type |= value
    return bool(machine_type & TREADMILL_BIT) if machine_type else None


def _length(flags: int, pace_size: int) -> int:
    """Bytes a packet with these flags should have."""
    size = 2 if flags & 1 else 4
    for bit, fields in _FIELDS:
        if flags >> bit & 1:
            size += sum(pace_size if f[0] == _PACE else f[1] for f in fields)
    return size


def parse(data: bytes) -> dict | None:
    """Turn one treadmill data packet into readings, or None if unusable.

    Keys that may appear: speed and average_speed (km/h), distance (km),
    incline (%), elevation_gain (m), calories (kcal), heart_rate (bpm),
    elapsed (s). Only what the packet holds is returned.
    """
    if len(data) < 2:
        return None
    flags = int.from_bytes(data[0:2], "little")
    pace_size = 1
    if flags & 0x60 and len(data) != _length(flags, 1) and len(data) == _length(flags, 2):
        pace_size = 2

    readings: dict = {}
    offset = 2
    if not flags & 1:  # bit 0 is "more data": 0 means speed is in this packet
        if len(data) < 4:
            return None
        readings["speed"] = round(int.from_bytes(data[2:4], "little") * 0.01, 2)
        offset = 4
    for bit, fields in _FIELDS:
        if not flags >> bit & 1:
            continue
        for name, size, signed, scale, missing in fields:
            if name == _PACE:
                size, name = pace_size, None
            chunk = data[offset : offset + size]
            if len(chunk) < size:  # cut short: keep what was complete
                return readings or None
            offset += size
            value = int.from_bytes(chunk, "little", signed=signed)
            if name is None or value == missing:
                continue
            readings[name] = value if scale == 1 else round(value * scale, 3)
    return readings or None


class Session:
    """The running readings. Fills in distance and time if the treadmill doesn't."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.data: dict = {}
        self._sent: set[str] = set()
        self._first: float | None = None
        self._last: float | None = None

    def apply(self, frame: dict, now: float) -> None:
        """Merge one parsed packet that arrived at `now` (seconds)."""
        if self._first is None:
            self._first = now
        speed = self.data.get("speed") or 0.0
        gap = now - self._last if self._last is not None else 0.0
        self._last = now
        self._sent.update(frame)
        if now - self._first >= SETTLE_SECONDS:
            step = gap if 0 < gap <= MAX_GAP_SECONDS and speed > 0 else 0.0
            if "distance" not in self._sent:
                self.data["distance"] = self.data.get("distance", 0.0) + speed * step / 3600
            if "elapsed" not in self._sent:
                self.data["elapsed"] = self.data.get("elapsed", 0.0) + step
        self.data.update(frame)

    def quiet(self) -> bool:
        """No data for a while: the belt has stopped. True if that is a change."""
        if not self.data.get("speed"):
            return False
        self.data["speed"] = 0.0
        return True


def odometer_step(last: float | None, current: float) -> float:
    """Distance to add to the lifetime total when a session goes last -> current."""
    if last is None:
        return 0.0  # first reading after a restart: may already be counted
    if current >= last:
        return current - last
    return current  # the treadmill started a new session from 0


def clean_text(raw: bytes) -> str | None:
    """A readable name from a Bluetooth text value, or None."""
    text = bytes(raw).split(b"\0")[0].decode("utf-8", "ignore").strip()
    text = "".join(char for char in text if char.isprintable())
    return text[:64] or None
