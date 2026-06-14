#!/usr/bin/env python3
"""Remember GPS 路線影片生成器 — 圖形介面入口。"""

from __future__ import annotations

import sys
from pathlib import Path


def _bootstrap_import_path() -> None:
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        base = Path(__file__).resolve().parent
    base_str = str(base)
    if base_str not in sys.path:
        sys.path.insert(0, base_str)


_bootstrap_import_path()


def _patch_frozen_metadata() -> None:
    if not getattr(sys, "frozen", False):
        return
    import importlib.metadata as metadata

    original_version = metadata.version

    def version(name: str) -> str:
        try:
            return original_version(name)
        except metadata.PackageNotFoundError:
            return "0.0.0"

    metadata.version = version


_patch_frozen_metadata()

import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from src.config import RESOLUTION_PRESETS, VideoSettings
from src.gps_loader import load_track
from src.paths import configure_runtime, default_output_path
from src.photo_matcher import match_photos_to_track
from src.video_generator import generate_video

configure_runtime()


class RememberApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Remember 路線影片生成器")
        self.geometry("720x540")
        self.minsize(640, 500)

        self._cancel_event = threading.Event()
        self._worker: threading.Thread | None = None

        self.gps_path = tk.StringVar()
        self.photo_path = tk.StringVar()
        self.output_path = tk.StringVar(value=str(default_output_path()))
        self.preset = tk.StringVar(value="16:9 1080p")
        self.duration = tk.DoubleVar(value=60.0)
        self.fps = tk.IntVar(value=30)
        self.status = tk.StringVar(value="請選擇 GPS 檔案與輸出位置")

        self._build_ui()

    def _build_ui(self) -> None:
        padding = {"padx": 12, "pady": 6}
        root = ttk.Frame(self)
        root.pack(fill=tk.BOTH, expand=True, padx=16, pady=16)

        ttk.Label(root, text="Remember 路線影片生成器", font=("Microsoft JhengHei UI", 16, "bold")).pack(
            anchor=tk.W, pady=(0, 12)
        )
        ttk.Label(
            root,
            text="匯入含時間的 GPS 軌跡（GPX / CSV）與照片，生成動態路線影片。",
            wraplength=660,
        ).pack(anchor=tk.W, pady=(0, 16))

        self._file_row(root, "GPS 軌跡檔", self.gps_path, self._pick_gps)
        self._file_row(root, "照片（檔案或資料夾，可選）", self.photo_path, self._pick_photos)
        self._file_row(root, "輸出影片", self.output_path, self._pick_output)

        settings = ttk.LabelFrame(root, text="影片設定")
        settings.pack(fill=tk.X, pady=12)

        ttk.Label(settings, text="尺寸與畫質").grid(row=0, column=0, sticky=tk.W, **padding)
        preset_box = ttk.Combobox(
            settings,
            textvariable=self.preset,
            values=list(RESOLUTION_PRESETS.keys()),
            state="readonly",
            width=24,
        )
        preset_box.grid(row=0, column=1, sticky=tk.W, **padding)

        ttk.Label(settings, text="影片長度（秒）").grid(row=1, column=0, sticky=tk.W, **padding)
        ttk.Spinbox(settings, from_=10, to=300, increment=5, textvariable=self.duration, width=10).grid(
            row=1, column=1, sticky=tk.W, **padding
        )

        ttk.Label(settings, text="FPS").grid(row=2, column=0, sticky=tk.W, **padding)
        ttk.Spinbox(settings, from_=24, to=60, increment=1, textvariable=self.fps, width=10).grid(
            row=2, column=1, sticky=tk.W, **padding
        )

        self.progress = ttk.Progressbar(root, mode="determinate")
        self.progress.pack(fill=tk.X, pady=(8, 4))

        ttk.Label(root, textvariable=self.status, wraplength=660).pack(anchor=tk.W, pady=(4, 12))

        actions = ttk.Frame(root)
        actions.pack(fill=tk.X)
        self.cancel_btn = ttk.Button(actions, text="取消", command=self._request_cancel, state=tk.DISABLED)
        self.cancel_btn.pack(side=tk.RIGHT, padx=(8, 0))
        self.generate_btn = ttk.Button(actions, text="生成影片", command=self._start_generation)
        self.generate_btn.pack(side=tk.RIGHT)

    def _file_row(self, parent: ttk.Frame, label: str, variable: tk.StringVar, command) -> None:
        frame = ttk.Frame(parent)
        frame.pack(fill=tk.X, pady=4)
        ttk.Label(frame, text=label, width=22).pack(side=tk.LEFT)
        ttk.Entry(frame, textvariable=variable).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        ttk.Button(frame, text="瀏覽...", command=command).pack(side=tk.RIGHT)

    def _pick_gps(self) -> None:
        path = filedialog.askopenfilename(
            title="選擇 GPS 檔案",
            filetypes=[("GPS 檔案", "*.gpx *.csv"), ("GPX", "*.gpx"), ("CSV", "*.csv"), ("所有檔案", "*.*")],
        )
        if path:
            self.gps_path.set(path)

    def _pick_photos(self) -> None:
        path = filedialog.askdirectory(title="選擇照片資料夾")
        if path:
            self.photo_path.set(path)
            return

        path = filedialog.askopenfilenames(
            title="選擇照片",
            filetypes=[("影像", "*.jpg *.jpeg *.png *.webp"), ("所有檔案", "*.*")],
        )
        if path:
            self.photo_path.set(";".join(path))

    def _pick_output(self) -> None:
        path = filedialog.asksaveasfilename(
            title="儲存影片",
            defaultextension=".mp4",
            filetypes=[("MP4 影片", "*.mp4")],
        )
        if path:
            self.output_path.set(path)

    def _resolve_settings(self) -> VideoSettings:
        base = RESOLUTION_PRESETS[self.preset.get()]
        return VideoSettings(
            aspect_ratio=base.aspect_ratio,
            quality=base.quality,
            fps=int(self.fps.get()),
            duration_seconds=float(self.duration.get()),
        )

    def _resolve_photo_paths(self) -> list[str]:
        raw = self.photo_path.get().strip()
        if not raw:
            return []
        if ";" in raw:
            return [part for part in raw.split(";") if part.strip()]
        return [raw]

    def _set_busy(self, busy: bool) -> None:
        state = tk.DISABLED if busy else tk.NORMAL
        self.generate_btn.config(state=state)
        self.cancel_btn.config(state=tk.NORMAL if busy else tk.DISABLED)

    def _request_cancel(self) -> None:
        self._cancel_event.set()
        self.status.set("正在取消...")

    def _start_generation(self) -> None:
        gps = self.gps_path.get().strip()
        output = self.output_path.get().strip()
        if not gps:
            messagebox.showwarning("缺少檔案", "請先選擇 GPS 軌跡檔")
            return
        if not Path(gps).is_file():
            messagebox.showwarning("檔案不存在", f"找不到 GPS 檔案：\n{gps}")
            return
        if not output:
            messagebox.showwarning("缺少輸出", "請設定輸出影片路徑")
            return

        self._cancel_event.clear()
        self._set_busy(True)
        self.progress["value"] = 0
        self.status.set("準備中...")

        self._worker = threading.Thread(target=self._run_generation, daemon=True)
        self._worker.start()

    def _run_generation(self) -> None:
        try:
            self.after(0, lambda: self._update_progress(0, "讀取 GPS 軌跡..."))
            track = load_track(self.gps_path.get().strip())
            self.after(0, lambda: self._update_progress(1, "匹配照片時間..."))
            photos = match_photos_to_track(track, self._resolve_photo_paths())
            settings = self._resolve_settings()

            def on_progress(current: int, total: int, message: str) -> None:
                pct = 0 if total == 0 else (current / total) * 100
                self.after(0, lambda p=pct, m=message: self._update_progress(p, m))

            def is_cancelled() -> bool:
                return self._cancel_event.is_set()

            generate_video(
                track=track,
                photos=photos,
                output_path=self.output_path.get().strip(),
                settings=settings,
                progress_callback=on_progress,
                cancel_callback=is_cancelled,
            )
            self.after(0, lambda: self._on_success(settings.label, len(photos)))
        except InterruptedError:
            self.after(0, self._on_cancel)
        except Exception as exc:
            self.after(0, lambda: self._on_error(str(exc)))

    def _update_progress(self, pct: float, message: str) -> None:
        self.progress["value"] = pct
        self.status.set(message)

    def _on_success(self, label: str, photo_count: int) -> None:
        self.progress["value"] = 100
        self.status.set(f"完成！已輸出 {label} 影片，匹配 {photo_count} 張照片。")
        self._set_busy(False)
        messagebox.showinfo("完成", f"影片已生成：\n{self.output_path.get()}")

    def _on_cancel(self) -> None:
        self.progress["value"] = 0
        self.status.set("已取消生成。")
        self._set_busy(False)

    def _on_error(self, message: str) -> None:
        self.status.set(f"錯誤：{message}")
        self._set_busy(False)
        messagebox.showerror("生成失敗", message)


def main() -> None:
    app = RememberApp()
    app.mainloop()


if __name__ == "__main__":
    main()
