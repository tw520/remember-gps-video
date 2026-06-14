from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from typing import Callable

import contextily as cx
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pyproj import Transformer
from shapely.geometry import LineString

from .config import VideoSettings
from .gps_loader import TrackPoint
from .photo_matcher import MatchedPhoto

_transformer = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)

StatusCallback = Callable[[str, float], None]
CancelCallback = Callable[[], bool]


@dataclass
class RenderContext:
    track: list[TrackPoint]
    photos: list[MatchedPhoto]
    settings: VideoSettings
    output_size: tuple[int, int]
    xs: np.ndarray
    ys: np.ndarray
    view_span: float
    total_seconds: float
    map_height: int
    photo_mercator: list[tuple[float, float, int]]
    basemap: Image.Image
    basemap_bounds: tuple[float, float, float, float]
    photo_thumbs: dict[str, Image.Image] = field(default_factory=dict)


def _to_mercator(lons: np.ndarray, lats: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    xs, ys = _transformer.transform(lons, lats)
    return np.asarray(xs), np.asarray(ys)


def _interpolate_progress(
    track: list[TrackPoint], xs: np.ndarray, ys: np.ndarray, progress: float
) -> tuple[float, float, float, int]:
    if len(track) == 1:
        return float(xs[0]), float(ys[0]), 0.0, 0

    total_distance = track[-1].cumulative_distance_m
    if total_distance <= 0:
        idx = min(int(progress * (len(track) - 1)), len(track) - 1)
        return float(xs[idx]), float(ys[idx]), track[idx].cumulative_distance_m, idx

    target = progress * total_distance
    for idx in range(len(track) - 1):
        start = track[idx]
        end = track[idx + 1]
        if end.cumulative_distance_m >= target:
            span = end.cumulative_distance_m - start.cumulative_distance_m
            ratio = 0.0 if span <= 0 else (target - start.cumulative_distance_m) / span
            x = xs[idx] + (xs[idx + 1] - xs[idx]) * ratio
            y = ys[idx] + (ys[idx + 1] - ys[idx]) * ratio
            return float(x), float(y), target, idx

    last_idx = len(track) - 1
    return float(xs[last_idx]), float(ys[last_idx]), track[last_idx].cumulative_distance_m, last_idx


def _trail_cutoff_index(track: list[TrackPoint], distance_m: float) -> int:
    for idx, point in enumerate(track):
        if point.cumulative_distance_m >= distance_m:
            return max(idx, 1)
    return len(track)


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/msjh.ttc",
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/arial.ttf",
        "/System/Library/Fonts/PingFang.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _format_duration(seconds: float) -> str:
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _format_distance(meters: float) -> str:
    if meters >= 1000:
        return f"{meters / 1000:.2f} km"
    return f"{meters:.0f} m"


def _fallback_basemap(pixel_width: int, pixel_height: int) -> Image.Image:
    image = Image.new("RGB", (pixel_width, pixel_height), (216, 230, 208))
    draw = ImageDraw.Draw(image)
    step = max(min(pixel_width, pixel_height) // 16, 24)
    for x in range(0, pixel_width, step):
        draw.line([(x, 0), (x, pixel_height)], fill=(190, 210, 180), width=1)
    for y in range(0, pixel_height, step):
        draw.line([(0, y), (pixel_width, y)], fill=(190, 210, 180), width=1)
    return image


def _render_basemap(
    xmin: float,
    xmax: float,
    ymin: float,
    ymax: float,
    pixel_width: int,
    pixel_height: int,
) -> Image.Image:
    fig_w = max(pixel_width / 100, 1)
    fig_h = max(pixel_height / 100, 1)
    fig, ax = plt.subplots(figsize=(fig_w, fig_h), dpi=100)
    fig.patch.set_facecolor("#eef2f7")
    ax.set_facecolor("#d8e6d0")
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_aspect("equal")
    ax.axis("off")

    try:
        cx.add_basemap(ax, source=cx.providers.OpenStreetMap.Mapnik, zoom="auto")
    except Exception:
        pass

    buffer = BytesIO()
    fig.savefig(buffer, format="png", bbox_inches="tight", pad_inches=0, facecolor=fig.get_facecolor())
    plt.close(fig)
    buffer.seek(0)
    image = Image.open(buffer).convert("RGB")
    return image.resize((pixel_width, pixel_height), Image.Resampling.LANCZOS)


def _render_basemap_with_timeout(
    xmin: float,
    xmax: float,
    ymin: float,
    ymax: float,
    pixel_width: int,
    pixel_height: int,
    timeout_seconds: float = 90.0,
) -> Image.Image:
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(
            _render_basemap,
            xmin,
            xmax,
            ymin,
            ymax,
            pixel_width,
            pixel_height,
        )
        try:
            return future.result(timeout=timeout_seconds)
        except FuturesTimeoutError:
            return _fallback_basemap(pixel_width, pixel_height)
        except Exception:
            return _fallback_basemap(pixel_width, pixel_height)


def _mercator_to_pixel(
    x: float,
    y: float,
    bounds: tuple[float, float, float, float],
    img_w: int,
    img_h: int,
) -> tuple[float, float]:
    xmin, xmax, ymin, ymax = bounds
    px = (x - xmin) / (xmax - xmin) * img_w
    py = (ymax - y) / (ymax - ymin) * img_h
    return px, py


def _crop_map_view(
    basemap: Image.Image,
    bounds: tuple[float, float, float, float],
    cx_pos: float,
    cy_pos: float,
    view_span: float,
    out_w: int,
    out_h: int,
) -> Image.Image:
    img_w, img_h = basemap.size
    half = view_span / 2
    vx0, vx1 = cx_pos - half, cx_pos + half
    vy0, vy1 = cy_pos - half, cy_pos + half

    px0, py0 = _mercator_to_pixel(vx0, vy1, bounds, img_w, img_h)
    px1, py1 = _mercator_to_pixel(vx1, vy0, bounds, img_w, img_h)

    left = int(max(0, min(px0, px1)))
    top = int(max(0, min(py0, py1)))
    right = int(min(img_w, max(px0, px1)))
    bottom = int(min(img_h, max(py0, py1)))

    if right - left < 2 or bottom - top < 2:
        return basemap.resize((out_w, out_h), Image.Resampling.LANCZOS)

    return basemap.crop((left, top, right, bottom)).resize((out_w, out_h), Image.Resampling.LANCZOS)


def _draw_route_overlay(
    base: Image.Image,
    bounds_view: tuple[float, float, float, float],
    xs: np.ndarray,
    ys: np.ndarray,
    trail_end: int,
    cx_pos: float,
    cy_pos: float,
    photo_points: list[tuple[float, float, int]],
    track_idx: int,
) -> Image.Image:
    draw = ImageDraw.Draw(base)
    out_w, out_h = base.size
    vx0, vx1, vy0, vy1 = bounds_view

    def to_px(x: float, y: float) -> tuple[float, float]:
        px = (x - vx0) / (vx1 - vx0) * out_w
        py = (vy1 - y) / (vy1 - vy0) * out_h
        return px, py

    if len(xs) >= 2:
        full_line = [to_px(float(x), float(y)) for x, y in zip(xs, ys)]
        draw.line(full_line, fill=(255, 255, 255), width=6)

    if trail_end >= 1:
        trail_line = [to_px(float(x), float(y)) for x, y in zip(xs[:trail_end], ys[:trail_end])]
        if len(trail_line) >= 2:
            draw.line(trail_line, fill=(255, 77, 79), width=4)

    for px_m, py_m, photo_index in photo_points:
        if photo_index <= track_idx:
            x, y = to_px(px_m, py_m)
            r = 6
            draw.ellipse((x - r, y - r, x + r, y + r), fill=(250, 173, 20), outline=(255, 255, 255), width=2)

    cx, cy = to_px(cx_pos, cy_pos)
    r = 9
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(22, 119, 255), outline=(255, 255, 255), width=2)
    return base


def _draw_photo_panel(
    base: Image.Image,
    photos: list[MatchedPhoto],
    thumbs: dict[str, Image.Image],
    panel_height: int,
) -> Image.Image:
    if not photos:
        return base

    width, height = base.size
    overlay = Image.new("RGBA", (width, panel_height), (255, 255, 255, 235))
    draw = ImageDraw.Draw(overlay)
    font = _load_font(max(16, panel_height // 18))

    thumb_size = panel_height - 24
    gap = 12
    x = 16
    max_thumbs = max(1, (width - 32) // (thumb_size + gap))

    for photo in photos[-max_thumbs:]:
        thumb = thumbs.get(str(photo.path))
        if thumb is None:
            continue
        img = thumb.copy()
        y = (panel_height - img.height) // 2
        overlay.paste(img, (x, y))
        x += img.width + gap

    draw.text((16, 8), "沿途照片", fill=(30, 30, 30), font=font)
    combined = base.convert("RGBA")
    combined.paste(overlay, (0, height - panel_height), overlay)
    return combined.convert("RGB")


def _draw_stats_bar(
    base: Image.Image,
    elapsed_seconds: float,
    distance_m: float,
    progress_pct: float,
) -> Image.Image:
    width, _ = base.size
    bar_height = max(48, base.size[1] // 18)
    overlay = Image.new("RGBA", (width, bar_height), (20, 24, 33, 210))
    draw = ImageDraw.Draw(overlay)
    font = _load_font(max(18, bar_height // 2))

    texts = [
        f"時間 {_format_duration(elapsed_seconds)}",
        f"距離 {_format_distance(distance_m)}",
        f"進度 {progress_pct:.0f}%",
    ]
    spacing = width // (len(texts) + 1)
    for idx, text in enumerate(texts, start=1):
        bbox = draw.textbbox((0, 0), text, font=font)
        text_w = bbox[2] - bbox[0]
        x = spacing * idx - text_w // 2
        y = (bar_height - (bbox[3] - bbox[1])) // 2
        draw.text((x, y), text, fill=(240, 240, 240), font=font)

    combined = base.convert("RGBA")
    combined.paste(overlay, (0, 0), overlay)
    return combined.convert("RGB")


def _preload_photo_thumbs(photos: list[MatchedPhoto], max_size: int) -> dict[str, Image.Image]:
    thumbs: dict[str, Image.Image] = {}
    for photo in photos:
        key = str(photo.path)
        try:
            with Image.open(photo.path) as img:
                img = img.convert("RGB")
                img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
                thumbs[key] = img.copy()
        except OSError:
            continue
    return thumbs


def build_render_context(
    track: list[TrackPoint],
    photos: list[MatchedPhoto],
    settings: VideoSettings,
    status_callback: StatusCallback | None = None,
    cancel_callback: CancelCallback | None = None,
) -> RenderContext:
    def report(message: str, step_ratio: float) -> None:
        if cancel_callback and cancel_callback():
            raise InterruptedError("使用者已取消生成")
        if status_callback:
            status_callback(message, step_ratio)

    width, height = settings.width, settings.height
    report("計算路線範圍...", 0.2)

    lons = np.array([p.longitude for p in track])
    lats = np.array([p.latitude for p in track])
    xs, ys = _to_mercator(lons, lats)

    route = LineString(list(zip(xs, ys)))
    bounds = route.bounds
    span = max(bounds[2] - bounds[0], bounds[3] - bounds[1], 800.0)
    view_span = max(span * 0.35, 1200.0)
    padding = view_span * 1.2

    xmin = bounds[0] - padding
    xmax = bounds[2] + padding
    ymin = bounds[1] - padding
    ymax = bounds[3] + padding

    map_ratio = 0.72 if photos else 0.88
    map_height = int(height * map_ratio)
    basemap_width = min(max(width, 960), 1920)
    basemap_height = min(max(map_height, 540), 1080)

    report("下載地圖圖資（需連線，約 10–60 秒）...", 0.45)
    basemap = _render_basemap_with_timeout(
        xmin,
        xmax,
        ymin,
        ymax,
        basemap_width,
        basemap_height,
    )

    report("載入照片縮圖...", 0.85)

    photo_mercator: list[tuple[float, float, int]] = []
    for photo in photos:
        px, py = _to_mercator(
            np.array([photo.longitude]),
            np.array([photo.latitude]),
        )
        photo_mercator.append((float(px[0]), float(py[0]), photo.track_index))

    start_time = track[0].timestamp
    end_time = track[-1].timestamp
    total_seconds = max((end_time - start_time).total_seconds(), 1.0)

    thumb_size = max(int(height * 0.12), 96)
    photo_thumbs = _preload_photo_thumbs(photos, thumb_size)
    report("準備完成，開始渲染...", 1.0)

    return RenderContext(
        track=track,
        photos=photos,
        settings=settings,
        output_size=(width, height),
        xs=xs,
        ys=ys,
        view_span=view_span,
        total_seconds=total_seconds,
        map_height=map_height,
        photo_mercator=photo_mercator,
        basemap=basemap,
        basemap_bounds=(xmin, xmax, ymin, ymax),
        photo_thumbs=photo_thumbs,
    )


def render_frame(ctx: RenderContext, frame_index: int, total_frames: int) -> np.ndarray:
    width, height = ctx.output_size
    progress = frame_index / max(total_frames - 1, 1)

    cx_pos, cy_pos, distance_m, track_idx = _interpolate_progress(
        ctx.track, ctx.xs, ctx.ys, progress
    )
    half = ctx.view_span / 2
    view_bounds = (cx_pos - half, cx_pos + half, cy_pos - half, cy_pos + half)

    map_img = _crop_map_view(
        ctx.basemap,
        ctx.basemap_bounds,
        cx_pos,
        cy_pos,
        ctx.view_span,
        width,
        ctx.map_height,
    )

    trail_end = _trail_cutoff_index(ctx.track, distance_m)
    map_img = _draw_route_overlay(
        map_img,
        view_bounds,
        ctx.xs,
        ctx.ys,
        trail_end,
        cx_pos,
        cy_pos,
        ctx.photo_mercator,
        track_idx,
    )

    canvas = Image.new("RGB", (width, height), (238, 242, 247))
    canvas.paste(map_img, (0, (height - ctx.map_height) // 2))

    elapsed = progress * ctx.total_seconds
    canvas = _draw_stats_bar(canvas, elapsed, distance_m, progress * 100)

    visible = [photo for photo in ctx.photos if photo.track_index <= track_idx]
    if visible:
        panel_height = height - ctx.map_height - max(48, height // 18)
        panel_height = max(panel_height, int(height * 0.12))
        canvas = _draw_photo_panel(canvas, visible, ctx.photo_thumbs, panel_height)

    return np.asarray(canvas)
