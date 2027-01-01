"""Parse a GPX route and position a point along it by miles travelled.

Pure functions, no Home Assistant imports, so this is unit-testable. The route
is the list of track/route points from the GPX; the dot advances by true
arc-length (miles). At the end a loop goes round again, and a route that ends
somewhere else is walked back the other way.
"""
from __future__ import annotations

import bisect
import math
import xml.etree.ElementTree as ET

EARTH_MILES = 3958.7613
LOOP_GAP_MILES = 0.05  # ends closer than this (about 80 m) count as a loop


def haversine_miles(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1 = math.radians(a[0]), math.radians(a[1])
    lat2, lon2 = math.radians(b[0]), math.radians(b[1])
    d_lat, d_lon = lat2 - lat1, lon2 - lon1
    h = math.sin(d_lat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(d_lon / 2) ** 2
    return 2 * EARTH_MILES * math.asin(min(1.0, math.sqrt(h)))


def parse_points(text: str) -> list[tuple[float, float]]:
    """Return (lat, lon) for every <trkpt> or <rtept>, namespaces ignored."""
    points: list[tuple[float, float]] = []
    root = ET.fromstring(text)
    for element in root.iter():
        tag = element.tag.rsplit("}", 1)[-1]
        if tag in ("trkpt", "rtept"):
            lat, lon = element.get("lat"), element.get("lon")
            try:
                points.append((float(lat), float(lon)))
            except (TypeError, ValueError):
                continue
    return points


def build_route(points: list[tuple[float, float]]) -> tuple[list, list]:
    """Return (points, cumulative_miles) with cumulative[0] = 0."""
    cumulative = [0.0]
    for i in range(1, len(points)):
        cumulative.append(cumulative[-1] + haversine_miles(points[i - 1], points[i]))
    return points, cumulative


def is_out_and_back(points: list) -> bool:
    """True when the route ends away from its start, so it is walked back."""
    return len(points) > 1 and haversine_miles(points[0], points[-1]) > LOOP_GAP_MILES


def position_at(
    points: list, cumulative: list, miles: float, out_and_back: bool = False
) -> tuple[float, float] | None:
    """Point `miles` along the route, interpolated between vertices.

    Past the end it starts over, or with out_and_back covers every second lap
    from the end back to the start.
    """
    if not points:
        return None
    if len(points) < 2:
        return points[0]
    total = cumulative[-1]
    if total <= 0:
        return points[0]
    lap, distance = divmod(miles, total)
    if out_and_back and lap % 2:
        distance = total - distance
    i = bisect.bisect_right(cumulative, distance) - 1
    i = max(0, min(i, len(points) - 2))
    segment = cumulative[i + 1] - cumulative[i]
    frac = 0.0 if segment <= 0 else (distance - cumulative[i]) / segment
    lat = points[i][0] + (points[i + 1][0] - points[i][0]) * frac
    lon = points[i][1] + (points[i + 1][1] - points[i][1]) * frac
    return lat, lon
