from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class AspectRatio(str, Enum):
    PORTRAIT_9_16 = "9:16"
    LANDSCAPE_16_9 = "16:9"


class VideoQuality(str, Enum):
    HD_720P = "720p"
    FULL_HD_1080P = "1080p"


@dataclass(frozen=True)
class VideoSettings:
    aspect_ratio: AspectRatio = AspectRatio.LANDSCAPE_16_9
    quality: VideoQuality = VideoQuality.FULL_HD_1080P
    fps: int = 30
    duration_seconds: float = 60.0

    @property
    def width(self) -> int:
        if self.aspect_ratio == AspectRatio.PORTRAIT_9_16:
            return 1080 if self.quality == VideoQuality.FULL_HD_1080P else 720
        return 1920 if self.quality == VideoQuality.FULL_HD_1080P else 1280

    @property
    def height(self) -> int:
        if self.aspect_ratio == AspectRatio.PORTRAIT_9_16:
            return 1920 if self.quality == VideoQuality.FULL_HD_1080P else 1280
        return 1080 if self.quality == VideoQuality.FULL_HD_1080P else 720

    @property
    def label(self) -> str:
        return f"{self.aspect_ratio.value} {self.quality.value}"


RESOLUTION_PRESETS: dict[str, VideoSettings] = {
    "16:9 1080p": VideoSettings(AspectRatio.LANDSCAPE_16_9, VideoQuality.FULL_HD_1080P),
    "16:9 720p": VideoSettings(AspectRatio.LANDSCAPE_16_9, VideoQuality.HD_720P),
    "9:16 1080p": VideoSettings(AspectRatio.PORTRAIT_9_16, VideoQuality.FULL_HD_1080P),
    "9:16 720p": VideoSettings(AspectRatio.PORTRAIT_9_16, VideoQuality.HD_720P),
}
