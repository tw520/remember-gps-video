from __future__ import annotations

import bisect
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PIL import Image, ExifTags

from .gps_loader import TrackPoint
from .utils import ensure_utc


@dataclass(frozen=True)
class MatchedPhoto:
    path: Path
    timestamp: datetime
    track_index: int
    latitude: float
    longitude: float


def _parse_exif_datetime(value: str) -> datetime:
    dt = datetime.strptime(value, "%Y:%m:%d %H:%M:%S")
    return ensure_utc(dt)


def _extract_photo_time(path: Path) -> datetime | None:
    try:
        with Image.open(path) as img:
            exif = img.getexif()
            if not exif:
                return None

            tag_map = {ExifTags.TAGS.get(k, k): v for k, v in exif.items()}
            dt_value = tag_map.get("DateTimeOriginal") or tag_map.get("DateTime")
            if isinstance(dt_value, str):
                return _parse_exif_datetime(dt_value)
    except OSError:
        return None
    return None


def _nearest_track_index(track: list[TrackPoint], moment: datetime) -> int:
    moment = ensure_utc(moment)
    times = [point.timestamp.timestamp() for point in track]
    pos = bisect.bisect_left(times, moment.timestamp())

    if pos <= 0:
        return 0
    if pos >= len(track):
        return len(track) - 1

    before = track[pos - 1]
    after = track[pos]
    if abs((after.timestamp - moment).total_seconds()) < abs((before.timestamp - moment).total_seconds()):
        return pos
    return pos - 1


def collect_photos(photo_paths: list[str | Path]) -> list[Path]:
    supported = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}
    result: list[Path] = []

    for item in photo_paths:
        path = Path(item)
        if path.is_dir():
            for child in sorted(path.rglob("*")):
                if child.suffix.lower() in supported and child.is_file():
                    result.append(child)
        elif path.is_file() and path.suffix.lower() in supported:
            result.append(path)

    return result


def match_photos_to_track(
    track: list[TrackPoint],
    photo_paths: list[str | Path],
    max_time_offset_seconds: float = 3600.0,
) -> list[MatchedPhoto]:
    if not track:
        return []

    start = track[0].timestamp
    end = track[-1].timestamp
    matched: list[MatchedPhoto] = []

    for path in collect_photos(photo_paths):
        photo_time = _extract_photo_time(path)
        if photo_time is None:
            continue

        photo_time = ensure_utc(photo_time)
        if photo_time < start or photo_time > end:
            continue

        idx = _nearest_track_index(track, photo_time)
        point = track[idx]
        offset = abs((point.timestamp - photo_time).total_seconds())
        if offset > max_time_offset_seconds:
            continue

        matched.append(
            MatchedPhoto(
                path=path,
                timestamp=photo_time,
                track_index=idx,
                latitude=point.latitude,
                longitude=point.longitude,
            )
        )

    matched.sort(key=lambda p: p.track_index)
    return matched
