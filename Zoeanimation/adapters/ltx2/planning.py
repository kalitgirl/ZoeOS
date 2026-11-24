"""Planning only: alignment assumptions are not verified upstream contracts."""
from dataclasses import dataclass
from .request import AnimationRequest


@dataclass(frozen=True)
class RenderPlan:
    width: int
    height: int
    frames: int
    output_buffer_bytes: int
    execution_ready: bool = False
    alignment_verified: bool = False


def plan(request: AnimationRequest, *, max_output_bytes: int = 512 * 1024**2) -> RenderPlan:
    # Provisional LTX-style alignment; never silently alter requested output.
    if request.width % 32 or request.height % 32:
        raise ValueError("Provisional spatial alignment requires multiples of 32")
    frames = request.requested_frames
    # Round up to a provisional 8n+1 temporal grid.
    aligned = ((frames - 1 + 7) // 8) * 8 + 1
    # RGB8 output storage only, NOT inference VRAM.
    size = request.width * request.height * aligned * 3
    if max_output_bytes <= 0 or size > max_output_bytes:
        raise ValueError("Planned RGB output exceeds configured buffer budget")
    return RenderPlan(request.width, request.height, aligned, size)
