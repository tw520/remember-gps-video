from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import gpxpy
import gpxpy.gpx

from .utils import ensure_utc


@dataclass(frozen=True)
class TrackPoint:
    latitude: float
    longitude: float
    elevation: float | None
    timestamp: datetime
    cumulative_distance_m: float = 0.0


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    from math import asin, cos, radians, sin, sqrt

    r = 6371000.0
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2 * r * asin(sqrt(a))


def _with_distances(points: list[TrackPoint]) -> list[TrackPoint]:
    if not points:
        return []

    result: list[TrackPoint] = []
    total = 0.0
    prev = points[0]
    result.append(
        TrackPoint(prev.latitude, prev.longitude, prev.elevation, prev.timestamp, 0.0)
    )

    for current in points[1:]:
        total += _haversine_m(prev.latitude, prev.longitude, current.latitude, current.longitude)
        result.append(
            TrackPoint(
                current.latitude,
                current.longitude,
                current.elevation,
                current.timestamp,
                total,
            )
        )
        prev = current

    return result


def load_gpx(path: str | Path) -> list[TrackPoint]:
    path = Path(path)
    with path.open("r", encoding="utf-8") as handle:
        gpx = gpxpy.parse(handle)

    raw: list[TrackPoint] = []
    for track in gpx.tracks:
        for segment in track.segments:
            for point in segment.points:
                if point.time is None:
                    continue
                raw.append(
                    TrackPoint(
                        latitude=point.latitude,
                        longitude=point.longitude,
                        elevation=point.elevation,
                        timestamp=ensure_utc(point.time),
                    )
                )

    if not raw:
        for waypoint in gpx.waypoints:
            if waypoint.time is None:
                continue
            raw.append(
                TrackPoint(
                    latitude=waypoint.latitude,
                    longitude=waypoint.longitude,
                    elevation=waypoint.elevation,
                    timestamp=ensure_utc(waypoint.time),
                )
            )

    raw.sort(key=lambda p: p.timestamp)
    return _with_distances(raw)


def load_csv(path: str | Path) -> list[TrackPoint]:
    """CSV columns: latitude, longitude, time (ISO), optional elevation."""
    path = Path(path)
    raw: list[TrackPoint] = []

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError("CSV 檔案缺少標題列")

        fields = {name.lower().strip(): name for name in reader.fieldnames}
        lat_key = fields.get("latitude") or fields.get("lat")
        lon_key = fields.get("longitude") or fields.get("lon") or fields.get("lng")
        time_key = fields.get("time") or fields.get("timestamp") or fields.get("datetime")
        ele_key = fields.get("elevation") or fields.get("ele") or fields.get("alt")

        if not lat_key or not lon_key or not time_key:
            raise ValueError("CSV 需要 latitude, longitude, time 欄位")

        for row in reader:
            ts = datetime.fromisoformat(row[time_key].strip().replace("Z", "+00:00"))
            elevation = float(row[ele_key]) if ele_key and row.get(ele_key) else None
            raw.append(
                TrackPoint(
                    latitude=float(row[lat_key]),
                    longitude=float(row[lon_key]),
                    elevation=elevation,
                    timestamp=ensure_utc(ts),
                )
            )

    raw.sort(key=lambda p: p.timestamp)
    return _with_distances(raw)


def load_track(path: str | Path) -> list[TrackPoint]:
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"找不到 GPS 檔案：{path}")
    suffix = path.suffix.lower()
    if suffix == ".gpx":
        points = load_gpx(path)
    elif suffix == ".csv":
        points = load_csv(path)
    else:
        raise ValueError(f"不支援的 GPS 格式: {suffix}，請使用 .gpx 或 .csv")

    if len(points) < 2:
        raise ValueError("GPS 軌跡至少需要 2 個含時間的點")
    return points
