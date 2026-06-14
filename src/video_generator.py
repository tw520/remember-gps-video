from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable

import imageio.v2 as imageio

from .config import VideoSettings
from .gps_loader import TrackPoint
from .map_renderer import build_render_context, render_frame
from .photo_matcher import MatchedPhoto


ProgressCallback = Callable[[int, int, str], None]
CancelCallback = Callable[[], bool]

PREP_PROGRESS_END = 8
RENDER_PROGRESS_END = 97


def _default_progress(current: int, total: int, message: str) -> None:
    pass


def _default_cancel() -> bool:
    return False


def _should_show_tqdm() -> bool:
    if getattr(sys, "frozen", False):
        return False
    stderr = getattr(sys, "stderr", None)
    return bool(stderr and stderr.isatty())


def _emit_progress(callback: ProgressCallback, percent: float, message: str) -> None:
    callback(min(int(percent), 100), 100, message)


def generate_video(
    track: list[TrackPoint],
    photos: list[MatchedPhoto],
    output_path: str | Path,
    settings: VideoSettings,
    progress_callback: ProgressCallback = _default_progress,
    cancel_callback: CancelCallback = _default_cancel,
) -> Path:
    if len(track) < 2:
        raise ValueError("GPS 軌跡至少需要 2 個時間點")

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    total_frames = max(int(settings.duration_seconds * settings.fps), settings.fps * 5)

    def prep_status(message: str, step_ratio: float) -> None:
        percent = step_ratio * PREP_PROGRESS_END
        _emit_progress(progress_callback, percent, message)

    if cancel_callback():
        raise InterruptedError("使用者已取消生成")

    prep_status("計算路線範圍...", 0.1)
    ctx = build_render_context(
        track,
        photos,
        settings,
        status_callback=prep_status,
        cancel_callback=cancel_callback,
    )

    _emit_progress(progress_callback, PREP_PROGRESS_END, "初始化影片編碼器...")

    writer = imageio.get_writer(
        output_path,
        fps=settings.fps,
        codec="libx264",
        quality=8,
        pixelformat="yuv420p",
        macro_block_size=1,
    )

    render_span = RENDER_PROGRESS_END - PREP_PROGRESS_END
    update_every = max(total_frames // 100, 1)

    try:
        frame_iter = range(total_frames)
        if _should_show_tqdm():
            from tqdm import tqdm

            frame_iter = tqdm(frame_iter, desc="渲染畫面", unit="frame")

        for frame_index in frame_iter:
            if cancel_callback():
                raise InterruptedError("使用者已取消生成")

            frame = render_frame(ctx, frame_index, total_frames)
            writer.append_data(frame)

            if frame_index == 0 or frame_index == total_frames - 1 or frame_index % update_every == 0:
                frame_ratio = (frame_index + 1) / total_frames
                percent = PREP_PROGRESS_END + frame_ratio * render_span
                _emit_progress(
                    progress_callback,
                    percent,
                    f"渲染畫面 {frame_index + 1}/{total_frames}（{percent:.0f}%）",
                )
    finally:
        writer.close()

    if cancel_callback():
        output_path.unlink(missing_ok=True)
        raise InterruptedError("使用者已取消生成")

    _emit_progress(progress_callback, 100, f"完成：{output_path}")
    return output_path
