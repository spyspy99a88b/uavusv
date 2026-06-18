import math
from typing import Tuple

from backend.sim.entities import PlatformState, Position

EARTH_RADIUS_M = 6371000.0


def clamp_heading(heading_deg: float) -> float:
    return heading_deg % 360.0


def destination(position: Position, heading_deg: float, distance_m: float) -> Position:
    if _is_planar(position):
        heading = math.radians(heading_deg)
        return Position(
            position.lat + math.cos(heading) * distance_m,
            position.lon + math.sin(heading) * distance_m,
        )
    bearing = math.radians(heading_deg)
    lat1 = math.radians(position.lat)
    lon1 = math.radians(position.lon)
    angular = distance_m / EARTH_RADIUS_M

    lat2 = math.asin(
        math.sin(lat1) * math.cos(angular)
        + math.cos(lat1) * math.sin(angular) * math.cos(bearing)
    )
    lon2 = lon1 + math.atan2(
        math.sin(bearing) * math.sin(angular) * math.cos(lat1),
        math.cos(angular) - math.sin(lat1) * math.sin(lat2),
    )
    return Position(math.degrees(lat2), math.degrees(lon2))


def distance_m(a: Position, b: Position) -> float:
    if _is_planar(a) or _is_planar(b):
        return math.hypot(b.lon - a.lon, b.lat - a.lat)
    lat1, lon1 = math.radians(a.lat), math.radians(a.lon)
    lat2, lon2 = math.radians(b.lat), math.radians(b.lon)
    d_lat = lat2 - lat1
    d_lon = lon2 - lon1
    h = (
        math.sin(d_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(d_lon / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(h))


def bearing_deg(a: Position, b: Position) -> float:
    if _is_planar(a) or _is_planar(b):
        return clamp_heading(math.degrees(math.atan2(b.lon - a.lon, b.lat - a.lat)))
    lat1, lat2 = math.radians(a.lat), math.radians(b.lat)
    d_lon = math.radians(b.lon - a.lon)
    y = math.sin(d_lon) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(d_lon)
    return clamp_heading(math.degrees(math.atan2(y, x)))


def move_platform(platform: PlatformState, dt_s: float) -> None:
    platform.position = destination(platform.position, platform.heading_deg, platform.speed_mps * dt_s)
    platform.track.append(platform.position)


def offset_xy(center: Position, east_m: float, north_m: float) -> Position:
    if _is_planar(center):
        return Position(center.lat + north_m, center.lon + east_m)
    first = destination(center, 0.0 if north_m >= 0 else 180.0, abs(north_m))
    return destination(first, 90.0 if east_m >= 0 else 270.0, abs(east_m))


def local_xy(center: Position, point: Position) -> Tuple[float, float]:
    if _is_planar(center) or _is_planar(point):
        return point.lon - center.lon, point.lat - center.lat
    d = distance_m(center, point)
    bearing = math.radians(bearing_deg(center, point))
    return d * math.sin(bearing), d * math.cos(bearing)


def _is_planar(position: Position) -> bool:
    return abs(position.lat) > 90 or abs(position.lon) > 180
