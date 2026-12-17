"""Where each narration piece's voice is, counted in written frames."""

from typing import Any, Awaitable, Callable, Dict, Optional

from services.vdoprocessing.cliptiming import write_audio_offset

from .common import logger


def _piece_lead(start_cues, piece: int) -> float:
    """The {start} cue of narration piece `piece`: `start_cues` is one per piece, or a single value for the first."""
    if isinstance(start_cues, (list, tuple)):
        value = start_cues[piece] if piece < len(start_cues) else None
    else:
        value = start_cues if piece == 0 else None
    return float(value or 0.0)


class VoiceClock:
    """`piece`: the narration piece now speaking (clips cut so far); `start`: the frame its voice began at, or None."""

    def __init__(
        self, fps: int, frame_state: Dict[str, Any], proc_ref: Dict[str, Any], piece_start_cues,
        write_frame: Callable[[bytes], Awaitable[None]],
    ) -> None:
        self.fps, self.frame_state, self.proc_ref = fps, frame_state, proc_ref
        self.piece_start_cues, self.write_frame = piece_start_cues, write_frame
        self.piece = 0
        self.start: Optional[float] = None

    def begin(self, offset_seconds: float) -> None:
        """The current piece's voice starts this long into its clip."""
        self.piece = self.frame_state["cuts"]
        self.start = self.frame_state["clip_start"] + offset_seconds * self.fps

    def card_hold(self, planned_s, audio_seconds, pop_s: float = 0.3):
        """The small card's hold before it grows fullscreen: the planned wait, or longer while this piece's voice is
        still talking (the trigger frame or a one-pace leg can arrive before it ends)."""
        left = 0.0
        if self.start is not None and audio_seconds:
            left = (self.start + float(audio_seconds) * self.fps - self.frame_state["count"]) / self.fps - pop_s
        hold = max(float(planned_s or 0.0), left)
        return hold if hold > 0 else (None if planned_s is None else 0.0)

    async def open_piece(self) -> None:
        """A new piece's opening is over: hold its last frame until the piece's {start}, as the leg's first piece
        does, and record the voice delay beside the clip."""
        lead = (self.frame_state["count"] - self.frame_state["clip_start"]) / self.fps
        cue = _piece_lead(self.piece_start_cues, self.frame_state["cuts"])
        if lead < cue and self.frame_state["last"] is not None:
            for _ in range(int(round((cue - lead) * self.fps))):
                await self.write_frame(self.frame_state["last"])
        write_audio_offset(self.proc_ref["real_path"], max(0.0, lead - cue))
        self.begin(max(0.0, lead - cue))
        logger.info("Piece opening %.2fs, {start} cue %.2fs -> narration delayed %.2fs.", lead, cue, max(0.0, lead - cue))

    async def begin_walk(self, output_path: str, start_cue_seconds: Optional[float],
                         hold: Optional[Callable[[int], Awaitable[bool]]] = None) -> None:
        """The leg's opening is over and the walker moves on the next frame: line the narration up with that
        moment (see start_cue_seconds) and record the delay beside the clip."""
        lead_in = self.frame_state["count"] / self.fps
        cue = float(start_cue_seconds) if start_cue_seconds is not None else 0.0
        if lead_in < cue and self.frame_state["last"] is not None:
            frames = int(round((cue - lead_in) * self.fps))
            if hold is None or not await hold(frames):
                for _ in range(frames):
                    await self.write_frame(self.frame_state["last"])
        write_audio_offset(output_path, max(0.0, lead_in - cue))
        self.begin(max(0.0, lead_in - cue))
        logger.info(
            "Leg opening %.2fs, {start} cue %s -> narration delayed %.2fs.",
            lead_in, f"{cue:.2f}s" if start_cue_seconds is not None else "none",
            max(0.0, lead_in - cue),
        )
