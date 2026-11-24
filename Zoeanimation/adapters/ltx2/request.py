"""Engine-neutral request metadata; no model execution or file access."""
from dataclasses import dataclass
from math import isfinite
from typing import Literal


@dataclass(frozen=True)
class AnimationRequest:
    prompt: str
    task: Literal["text_to_video", "image_to_video"] = "text_to_video"
    image_reference: str | None = None
    character_reference: str | None = None
    rig_reference: str | None = None
    camera_motion: str = ""
    body_motion: str = ""
    audio_reference: str | None = None
    width: int = 768
    height: int = 512
    fps: int = 24
    duration_seconds: float = 5.0

    def __post_init__(self):
        if self.task not in ("text_to_video", "image_to_video"):
            raise ValueError("Unsupported task")
        if not self.prompt.strip():
            raise ValueError("Prompt required")
        if self.task == "image_to_video" and not self.image_reference:
            raise ValueError("Image reference required")
        for name in ("width", "height", "fps"):
            value = getattr(self, name)
            if type(value) is not int or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        if not isfinite(self.duration_seconds) or self.duration_seconds <= 0:
            raise ValueError("Duration must be finite and positive")

    @property
    def requested_frames(self) -> int:
        return max(1, round(self.fps * self.duration_seconds))
