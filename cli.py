#!/usr/bin/env python3
"""命令列入口 — 適合批次或腳本使用。"""

from __future__ import annotations

import argparse
from pathlib import Path

from src.config import RESOLUTION_PRESETS, VideoSettings
from src.gps_loader import load_track
from src.photo_matcher import match_photos_to_track
from src.video_generator import generate_video


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Remember GPS 路線影片生成器")
    parser.add_argument("gps", help="GPS 軌跡檔 (.gpx 或 .csv)")
    parser.add_argument("-o", "--output", default="output/remember_video.mp4", help="輸出 MP4 路徑")
    parser.add_argument("-p", "--photos", nargs="*", default=[], help="照片檔案或資料夾")
    parser.add_argument(
        "--preset",
        choices=list(RESOLUTION_PRESETS.keys()),
        default="16:9 1080p",
        help="影片尺寸與畫質",
    )
    parser.add_argument("--duration", type=float, default=60.0, help="影片長度（秒）")
    parser.add_argument("--fps", type=int, default=30, help="影格率")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    base = RESOLUTION_PRESETS[args.preset]
    settings = VideoSettings(
        aspect_ratio=base.aspect_ratio,
        quality=base.quality,
        fps=args.fps,
        duration_seconds=args.duration,
    )

    track = load_track(args.gps)
    photos = match_photos_to_track(track, args.photos)

    def progress(current: int, total: int, message: str) -> None:
        pct = 0 if total == 0 else current / total * 100
        print(f"[{pct:5.1f}%] {message}")

    output = generate_video(track, photos, args.output, settings, progress)
    print(f"完成：{output}（{settings.label}，匹配 {len(photos)} 張照片）")


if __name__ == "__main__":
    main()
