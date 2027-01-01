"""Build the active route: the selected stored route, else a generated loop."""
from __future__ import annotations

import logging
import math

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from . import gpx

_LOGGER = logging.getLogger(__name__)

LOOP_STEPS = 180
METERS_PER_DEG = 111320.0
HOME_LOOP = "Home loop"
SHAPES = ("heart", "star", "figure8", "oval")


def _raw_shape(shape: str) -> list[tuple[float, float]]:
    """Unit-ish (x, y) points for the chosen fun shape, before centring/scaling."""
    if shape == "star":  # 5-pointed star: 10 alternating vertices
        raw = []
        for i in range(10):
            ang = math.pi / 2 + i * math.pi / 5
            r = 1.0 if i % 2 == 0 else 0.45
            raw.append((r * math.cos(ang), r * math.sin(ang)))
        return raw
    raw = []
    for k in range(LOOP_STEPS):
        t = 2 * math.pi * k / LOOP_STEPS
        if shape == "heart":
            x = 16 * math.sin(t) ** 3
            y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        elif shape == "figure8":
            x = math.sin(2 * t)
            y = math.sin(t)
        else:  # oval (organic)
            x = math.cos(t) + 0.3 * math.cos(2 * t)
            y = math.sin(t) + 0.3 * math.sin(3 * t)
        raw.append((x, y))
    return raw


def _loop_points(hass: HomeAssistant, entry: ConfigEntry) -> list:
    location = entry.options.get("location") or {}
    home_lat = location.get("latitude", hass.config.latitude) or 0.0
    home_lon = location.get("longitude", hass.config.longitude) or 0.0
    radius_deg = location.get("radius", 400.0) / METERS_PER_DEG
    shape = entry.options.get("loop_shape", "heart")
    if shape not in SHAPES:
        shape = "heart"

    raw = _raw_shape(shape)
    xs = [p[0] for p in raw]
    ys = [p[1] for p in raw]
    cx = (max(xs) + min(xs)) / 2
    cy = (max(ys) + min(ys)) / 2
    span = max(max(xs) - min(xs), max(ys) - min(ys)) or 1.0
    scale = 2 * radius_deg / span  # fit the shape within the chosen radius
    cos_lat = math.cos(math.radians(home_lat)) or 1.0

    points = []
    for x, y in raw:
        d_lat = (y - cy) * scale
        d_lon = (x - cx) * scale
        points.append((home_lat + d_lat, home_lon + d_lon / cos_lat))
    points.append(points[0])  # close the loop
    return points


def build_active(hass: HomeAssistant, entry: ConfigEntry, store) -> dict:
    """Return {points, cumulative, source, name} for the active route."""
    record = store.active() if store else None
    if record and len(record.get("points", [])) >= 2:
        points = [(float(p[0]), float(p[1])) for p in record["points"]]
        source = record.get("source", "gpx")
        name = record.get("name", "Route")
    else:
        points = _loop_points(hass, entry)
        source = "loop"
        name = HOME_LOOP
    pts, cumulative = gpx.build_route(points)
    return {
        "points": pts,
        "cumulative": cumulative,
        "out_and_back": gpx.is_out_and_back(pts),
        "source": source,
        "name": name,
    }


def points_from_gpx(text: str) -> list:
    """Parse GPX text into [[lat,lon], ...]; raises ValueError if too few points."""
    points = gpx.parse_points(text)
    if len(points) < 2:
        raise ValueError("no track points found in GPX")
    return [[lat, lon] for lat, lon in points]
