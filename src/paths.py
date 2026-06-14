from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    return getattr(sys, "frozen", False)


def app_root() -> Path:
    if is_frozen():
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def default_output_path() -> Path:
    output_dir = app_root() / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir / "remember_video.mp4"


def configure_runtime() -> None:
    """Ensure imports work in dev and PyInstaller bundle."""
    root = app_root()
    root_str = str(root)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)
