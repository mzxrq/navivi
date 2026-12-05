"""The walk's running state and the writers that dress each frame."""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
import numpy as np
from services.vdoprocessing.vdoexporter import VideoExporter
from .base import logger
from .overview_timing import warp_path
from services.vdoprocessing.overview_model import (
    PlaceTiming, known,
)


# Animation-loop tuning constants (not read from self.config/tuning).
_MIN_TRIGGER_GAP_FLOOR_SECONDS = 0.15  # floor effective_gap_frames shrinks to for a deep backlog


_DEFAULT_FREEZE_SECONDS = 4.0


# Longest the overview walker waits at a stop for the voice to reach its cue.
_MAX_CUE_WAIT_SECONDS = 20.0


# A walk re-timed to meet its cue runs at most this much slower / faster than planned.
_CATCH_UP_RANGE = (0.6, 2.5)  # matches overview_timing.MAX_WALK_SPEEDUP's raised cap


_MIN_RETIME_DELTA_FRAMES = 2  # a re-time (and a stretch worth re-timing) is at least this many frames


class _NoticeWriter:
    """Passes frames to `video` through the cluster zoom, then draws the stop-by notice over them while
    it is active, so every write path (walk, holds, batches) shows both."""

    def __init__(self, video: VideoExporter, renderer):
        self._video = video
        self._renderer = renderer

    def __getattr__(self, name):
        return getattr(self._video, name)

    def write(self, frame: np.ndarray) -> None:
        frame = self._renderer._apply_walk_zoom(frame)
        frame = self._renderer._apply_stopby_notice(frame)  # before the HUD: the rail starts right of what is up
        self._video.write(self._renderer._apply_hud(frame))


class _HudWriter(_NoticeWriter):
    """The HUD alone over `video`: the ending's frames, which no longer zoom or show a notice."""

    def write(self, frame: np.ndarray) -> None:
        self._video.write(self._renderer._apply_hud(frame))


@dataclass
class _Beat:
    """Where the walker is on one frame: path index, its dot, the dot one frame back, travel mode."""
    index: int
    cx: int
    cy: int
    px: int
    py: int
    mode: str


@dataclass
class _WalkClock:
    """The walk's own timeline. `wait` replays the current path frame that many
    more times (a cued stop's hold, its popup still fading in) so the picture
    stays in step with the voice. After a stop (its wait, card hold or
    stop-by cards) `catch_up_due` re-times the walk to the NEXT cued stop once,
    within _CATCH_UP_RANGE of its planned pace, so it never rushes or crawls
    (an unreachable cue just lands a little late/early)."""
    path: np.ndarray
    cum: Optional[np.ndarray]
    wait: int = 0
    catch_up_due: bool = False

    def frames(self):
        i = 0
        while i < len(self.path):
            yield i, self.path[i]
            while self.wait > 0:
                self.wait -= 1
                yield i, self.path[i]
            i += 1


@dataclass
class _WalkState:
    """Everything the animation loop carries from frame to frame."""
    video: _NoticeWriter
    current_bg: np.ndarray
    cap: object
    is_video: bool
    w: int
    h: int
    fps: int
    n_points: int
    smooth_path: np.ndarray
    cum: Optional[np.ndarray]
    total_dist: float
    mode_breakpoints: List[Tuple[float, str]]
    active_popups: List[Dict]
    stop_popup: Optional[Dict]
    route_obstacles: np.ndarray
    sequential_popups: List[Dict]
    smoothed_angle: float
    total_stops: int
    min_trigger_gap_frames: int
    last_trigger_frame: int
    baked_popups: List[Dict] = field(default_factory=list)
    path_history: List = field(default_factory=list)
    mode_history: List = field(default_factory=list)
    pending_popups: List[Dict] = field(default_factory=list)
    prev_cx: Optional[int] = None
    prev_cy: Optional[int] = None
    seq_ptr: int = 0
    # [NOTE] [Animation] path_history index of the most recently reached waypoint: the boundary
    # between "earlier, completed legs" (kept visible) and "the current leg" (hidden while its
    # arrival popup shows).
    last_leg_boundary: int = 0
    arrival_count: int = 0
    # [NOTE] [Animation] Last frame's pins + route with no popup card baked in, captured only on
    # the final iteration: self.last_frame can carry a card mid fade-out, which the recap would
    # bake into its background and then draw again on top (a ghosted double image).
    pre_popup_frame: Optional[np.ndarray] = None
    # Stays None if the walk has no frames at all (the card-hold tail checks it).
    frame_before_popups: Optional[np.ndarray] = None
    last_beat: Optional[_Beat] = None
    # The cards of earlier stops while the map is frozen on one (_arrive_frozen), for a zoomed frame.
    frozen_cards: List[Dict] = field(default_factory=list)


def _retime_walk(
    clock: _WalkClock, index: int, active_popups: List[Dict], frames_written: int, fps: int,
) -> None:
    """Re-times the walk from `index` to the next cued stop so it arrives on
    its cue (within _CATCH_UP_RANGE); later stops' expected frames shift with it."""
    ahead = [
        ap for ap in active_popups
        if known(PlaceTiming.from_popup(ap).cue_frame) is not None
        and known(PlaceTiming.from_popup(ap).expected_frame) is not None
        and PlaceTiming.from_popup(ap).expected_frame > index and not ap["data"].get("triggered")
    ]
    if not ahead:
        return
    nxt = min(ahead, key=lambda ap: PlaceTiming.from_popup(ap).expected_frame)
    end = int(PlaceTiming.from_popup(nxt).expected_frame)
    planned = end - index
    if planned < _MIN_RETIME_DELTA_FRAMES:
        return
    wanted = int(PlaceTiming.from_popup(nxt).cue_frame) - frames_written
    lo, hi = _CATCH_UP_RANGE
    new_len = int(round(min(max(wanted, planned / hi), planned / lo)))
    if abs(new_len - planned) < _MIN_RETIME_DELTA_FRAMES:
        return
    path, cum = clock.path, clock.cum
    xs, ys = [0.0, float(new_len)], [0.0, float(planned)]
    seg, seg_cum = warp_path(
        path[index:end + 1], cum[index:end + 1] if cum is not None else None,
        xs, ys, out_len=new_len + 1,
    )
    clock.path = np.concatenate([path[:index], seg, path[end + 1:]])
    if cum is not None:
        clock.cum = np.concatenate([cum[:index], seg_cum, cum[end + 1:]])
    shift = new_len - planned
    for ap in active_popups:
        ef = known(PlaceTiming.from_popup(ap).expected_frame)
        if ef is None or ef <= index:
            continue
        PlaceTiming.stamp(ap, expected_frame=(
            index + int(round((ef - index) * new_len / planned)) if ef <= end else ef + shift
        ))
    logger.info(
        "Overview: walk to stop #%s re-timed %.1fs -> %.1fs to meet its cue.",
        nxt.get("order"), planned / fps, new_len / fps,
    )
