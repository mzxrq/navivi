"""What a 2D leg is made of: its endpoints, landmark labels, scene and playback."""

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Tuple
import numpy as np
from services.mapfetcher.mapgeometry import RouteGeometryProcessor
from services.vdoprocessing.route_inputs import returns_to
from services.vdoprocessing.vdoexporter import VideoExporter


# ~30 m in degrees: a real GPS/routing match lands far closer; farther means "no match", not a wrong one.
_LOCATION_MATCH_MAX_DEGREES = 0.0003


# Route obstacle points handed to the popup layout are subsampled above this count.
_ROUTE_OBSTACLE_MAX_POINTS = 400


# Landmark label placement (pixels): frame margin, padding between boxes, inset of the box inside its sprite,
# and the candidate vertical nudges tried from the pin outward.
_LABEL_FRAME_MARGIN_PX = 20


_LABEL_BOX_PAD_PX = 3


_LABEL_SPRITE_INSET_PX = 4


_LABEL_PREFER_LEFT_MARGIN_PX = 260


_LABEL_FAR_SIDE_PENALTY = 50.0


_LABEL_NUDGE_WEIGHT = 10.0


_LABEL_Y_OFFSETS = [0]


def _output_is_valid(path, min_bytes: int = 1024) -> bool:
    """Checkpoint helper — see spatial_renderer/overview.py's identical
    copy for why this is duplicated instead of imported from
    videopipeline/helpers.py (circular import)."""
    try:
        p = Path(path)
        return p.is_file() and p.stat().st_size >= min_bytes
    except OSError:
        return False


def _is_stopby_entry(jw: Dict) -> bool:
    """job_config.json spells it "isStopBy" (as saved by the frontend); "is_stopby" only exists on normalized dicts."""
    return bool(jw.get("isStopBy", False) or jw.get("skipAssetGeneration"))


class _EndpointResolver:
    """Finds a leg endpoint's real position in the WHOLE route and its visit order.

    [NOTE] job_config's "waypoints" holds only the intermediate stops (the true start/end live in
    "start_point"/"end_point"), so positions are stored as `pos + 1` to line up with
    pins.label_and_color's index==0 ("S") / index==total-1 ("E") checks. Label text alone is not reliable
    (one place name can repeat along a route), hence id, then nearest coordinate, then fuzzy label.
    """

    def __init__(self, job_waypoints: List[Dict], job_config: Dict):
        self.job_waypoints = job_waypoints
        self.by_id: Dict[str, Tuple[int, int, bool]] = {}
        # (lat, lng, index, order, is_stopby) for every waypoint plus the true start/end.
        self.candidates: List[Tuple[float, float, int, Optional[int], bool]] = []
        # {position: the number its pin shows}, the overview's own numbering: a stop-by keeps the running
        # count (it shows a dot), a return stop repeats the number of the stop it comes back to.
        self.numbers: Dict[int, int] = {}
        start_pt = job_config.get("start_point") or {}
        end_pt = job_config.get("end_point") or {}
        if start_pt.get("lat") is not None:
            self.candidates.append((start_pt["lat"], start_pt.get("lng", start_pt.get("lon")), 0, None, False))
        self._add_waypoints()
        self.total_route_points = len(job_waypoints) + 2
        if end_pt.get("lat") is not None:
            self.candidates.append((
                end_pt["lat"], end_pt.get("lng", end_pt.get("lon")),
                self.total_route_points - 1, None, False,
            ))

    def _add_waypoints(self) -> None:
        order = 0
        for pos, jw in enumerate(self.job_waypoints):
            is_stopby = _is_stopby_entry(jw)
            back = returns_to(self.job_waypoints, pos)
            if not is_stopby and back is None:
                order += 1
            self.numbers[pos] = order if back is None else self.numbers[back]
            wp_id = jw.get("id")
            if wp_id:
                self.by_id[wp_id] = (pos + 1, self.numbers[pos], is_stopby)
            lat, lng = jw.get("lat"), jw.get("lng", jw.get("lon"))
            if lat is not None and lng is not None:
                self.candidates.append((lat, lng, pos + 1, self.numbers[pos], is_stopby))

    def resolve(
        self, waypoint_id: Optional[str], label: str,
        lat: Optional[float] = None, lng: Optional[float] = None,
    ):
        """(index, order, is_stopby) by exact id, else nearest coordinate, else fuzzy label; None if unresolved."""
        if waypoint_id and waypoint_id in self.by_id:
            return self.by_id[waypoint_id]
        if lat is not None and lng is not None and self.candidates:
            best = min(self.candidates, key=lambda c: (c[0] - lat) ** 2 + (c[1] - lng) ** 2)
            if math.hypot(best[0] - lat, best[1] - lng) <= _LOCATION_MATCH_MAX_DEGREES:
                return best[2], best[3], best[4]
        if not label:
            return None
        for pos, jw in enumerate(self.job_waypoints):
            jw_lbl = str(jw.get("label", ""))
            if jw_lbl and (jw_lbl in label or label in jw_lbl):
                return pos + 1, self.numbers[pos], _is_stopby_entry(jw)
        return None


def _marker_display_px(marker_data: Dict, extent, w: int, h: int) -> Tuple[float, float]:
    """Where a merged stop-by's pin is drawn.

    [NOTE] The nearest recorded-track pixel ("px") is wrong for a place only seen from a distance (an offshore
    island, a viewpoint), so a marker with its own lat/lng is reprojected (same fix as overview.py's stop-bys).
    """
    lat, lng = marker_data.get("lat"), marker_data.get("lng")
    if lat is None or lng is None or extent is None:
        return marker_data["px"][0], marker_data["px"][1]
    return RouteGeometryProcessor.project_latlon_to_pixel(lat, lng, extent, w, h)


def _overlap_with(box: Tuple[float, float, float, float], placed: List[Tuple[float, float, float, float]]):
    """(overlaps any placed box, total overlapped area)."""
    overlap = False
    overlap_area = 0.0
    for ob in placed:
        ix0 = max(box[0], ob[0])
        iy0 = max(box[1], ob[1])
        ix1 = min(box[2], ob[2])
        iy1 = min(box[3], ob[3])
        if ix0 < ix1 and iy0 < iy1:
            overlap = True
            overlap_area += (ix1 - ix0) * (iy1 - iy0)
    return overlap, overlap_area


def _place_landmark_label(item: Dict, sprites: Dict, placed: List, w: int, h: int, pin_gap: int):
    """Closest non-overlapping spot beside the pin: left/right side, minimal vertical nudges, so a label never
    drifts far from its pin. Falls back to the least-overlapping candidate when none is free."""
    base_x, base_y = item["pin_x"], item["pin_y"]
    best_placement = None
    min_overlap_area = float("inf")
    sides = ["left", "right"] if base_x > (w - _LABEL_PREFER_LEFT_MARGIN_PX) else ["right", "left"]
    margin = _LABEL_FRAME_MARGIN_PX
    for side in sides:
        sprite, anchor = sprites[side]
        sh, sw = sprite.shape[:2]
        if side == "left":
            bx1, bx2 = pin_gap, sw - pin_gap * 2
        else:
            bx1, bx2 = pin_gap * 2, sw - pin_gap
        by1, by2 = _LABEL_SPRITE_INSET_PX, sh - _LABEL_SPRITE_INSET_PX
        for dy in _LABEL_Y_OFFSETS:
            curr_y = base_y + dy
            rx0 = base_x - anchor[0] + bx1
            rx1 = base_x - anchor[0] + bx2
            ry0 = curr_y - anchor[1] + by1
            ry1 = curr_y - anchor[1] + by2
            if rx0 < margin or rx1 > (w - margin) or ry0 < margin or ry1 > (h - margin):
                continue
            pad = _LABEL_BOX_PAD_PX
            overlap, overlap_area = _overlap_with((rx0 - pad, ry0 - pad, rx1 + pad, ry1 + pad), placed)
            candidate = (side, base_x, curr_y, (rx0, ry0, rx1, ry1))
            if not overlap:
                return candidate
            dist_penalty = abs(dy) * _LABEL_NUDGE_WEIGHT + (_LABEL_FAR_SIDE_PENALTY if side != sides[0] else 0.0)
            total_score = overlap_area + dist_penalty
            if total_score < min_overlap_area:
                min_overlap_area = total_score
                best_placement = candidate
    return best_placement


class _LegTiming(NamedTuple):
    total_frames: int
    travel_duration: float
    real_duration: float
    pauses: List[Dict]
    paused_per_frame: List[bool]
    total_pause_seconds: float


class _IntroCard(NamedTuple):
    """The leg's summary card shown up front; its hold/exit are composited on the first real animation frames."""

    card: Optional[np.ndarray] = None
    hold_frames: int = 0
    exit_frames: int = 0
    slide_distance: float = 0.0


@dataclass
class _LegScene:
    """Everything about one leg that stays fixed while its frames play."""

    res_data: Dict
    res_points: List
    res_smooth_path: Any
    res_mode: str
    w: int
    h: int
    mid_marker_pins: List[Dict]
    landmark_items: List[Dict]
    landmark_sprites: Dict
    label_positions: Dict[Any, Tuple[str, int, int]]
    start_wp: Dict
    end_wp: Dict
    start_pin: Tuple[Any, Any]
    end_pin: Tuple[Any, Any]
    total_wp: int


@dataclass
class _LegPlayback:
    """Per-leg output and timing settings the frame loop needs."""

    video: VideoExporter
    fps: int
    fade_sec: float
    clip_hold_sec: float
    show_summary: bool
    real_duration: float
    arrival_hold_seconds: float
