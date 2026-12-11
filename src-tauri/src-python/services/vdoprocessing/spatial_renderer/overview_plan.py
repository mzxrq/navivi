"""The walk overview's plan: its stops, labels and how the walk is timed to the narration."""

import json
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Tuple
import numpy as np
from services import tuning, video_text
from services.mapfetcher.mapgeometry import RouteGeometryProcessor
from services.vdoprocessing.route_inputs import returns_to
from services.vdoprocessing.overview_settings import OverviewSettings
from .base import logger
from services.vdoprocessing.overview_model import (
    CardSpot, CardState, PlaceTiming, known,
)
from .overview_timing import (
    MAX_WALK_SPEEDUP,
    MIN_STOP_GAP_FRAMES,
    animation_frames,
    intro_frame_count,
    cap_segments,
    stop_targets,
    warp_controls,
    warp_path,
)


# Overview render tuning constants (none are read from self.config/tuning, they're fixed constants of this render).
_MIN_OVERVIEW_FRAMES = 10  # floor on num_frames even for a very short duration


_ROUTE_LATLON_SAMPLE_STRIDE = 500  # decimation stride for stage._route_latlon_path


_MIN_LEG_DISPLAY_SECONDS = 1.5  # floor on a flow-through popup's own leg_display_seconds


_EXPECTED_FRAME_SEARCH_MARGIN_MIN_FRAMES = 20  # floor on the expected-frame search window


_EXPECTED_FRAME_SEARCH_FRACTION = 0.05  # window size as a fraction of the path's frame count


_DEFAULT_INTRO_FREEZE_SECONDS = 3.0  # used when the start popup sets no freeze_seconds


_INTRO_CLEAN_HOLD_FRACTION_OF_FREEZE = 0.5  # clean-beat hold, as a fraction of intro_freeze_sec


# [NOTE] The walk never waits past this for the narration's {start} cue: a long opening line would otherwise hold
# the walker on the clean map well past the intro card's own freeze; the voice finishes it over the moving map.
_MAX_INTRO_WALK_START_SECONDS = 3.0


class _PathScale(NamedTuple):
    """What _estimate_frame searches: the raw waypoint polyline's cumulative distance and the animated path's own."""

    raw_cum: np.ndarray
    raw_total: float
    cum_smooth_dist: Optional[np.ndarray]
    total_smooth_dist: float
    num_frames: int


class _Walk(NamedTuple):
    """The animated path with its distance bookkeeping; leg capping and cue retiming each return a new one."""

    path: object  # smooth_path as build_overview_path returned it (later: the capped/warped one)
    arr: np.ndarray
    scale: _PathScale

    def with_path(self, path, cum_smooth_dist) -> "_Walk":
        arr = np.asarray(path, dtype=float)
        return _Walk(path, arr, self.scale._replace(cum_smooth_dist=cum_smooth_dist, num_frames=len(arr)))


class _OverviewJob(NamedTuple):
    """Everything render_overview resolved before the walk video starts (inputs, frame size, cue timing, path)."""

    current_bg: np.ndarray
    w: int
    h: int
    fps: int
    points: List
    popups: List
    summary: Optional[Dict]
    bounding_box: Optional[Dict[str, float]]
    preview_recap_only: bool
    overview_path: str
    audio_cues: Dict
    walk_start_frames: int
    num_frames: int
    mode_breakpoints: object
    smooth_path: object
    cum_smooth_dist: object
    total_smooth_dist: float


class _IntroCards(NamedTuple):
    """The start/stop preview cards of the intro and what is needed to redraw them."""

    cards: List[Dict]
    base_boxes: List
    active_popups: List[Dict]
    n_points: int


def _estimate_frame(scale: _PathScale, point_index: int) -> int:
    """Frame at which the walker has travelled this waypoint's share of the route.

    [NOTE] A pure 1D lookup of "how far travelled" on the speed-weighted path (cum_smooth_dist), with no notion of
    XY position, so a curve passing physically close to some OTHER point earlier can't fool it. Falls back to a
    frame-count fraction when there is no mode data to have produced cum_smooth_dist."""
    frac = scale.raw_cum[point_index] / scale.raw_total
    if scale.cum_smooth_dist is not None:
        target_dist = frac * scale.total_smooth_dist
        return int(np.searchsorted(scale.cum_smooth_dist, target_dist))
    return int(frac * (scale.num_frames - 1))


def _initial_walk(points, smooth_path, cum_smooth_dist, total_smooth_dist) -> _Walk:
    """Each waypoint's fraction of the route's physical length is taken over the raw polyline, so a route that
    loops or self-crosses doesn't affect it."""
    arr = np.asarray(smooth_path, dtype=float)
    raw_seg = np.hypot(
        np.diff([p[0] for p in points]), np.diff([p[1] for p in points])
    )
    raw_cum = np.concatenate([[0.0], np.cumsum(raw_seg)])
    raw_total = raw_cum[-1] if raw_cum[-1] > 0 else 1.0
    return _Walk(smooth_path, arr, _PathScale(raw_cum, raw_total, cum_smooth_dist, total_smooth_dist, len(arr)))


def _is_numbered_stop(ap: Dict, stop_popup: Optional[Dict]) -> bool:
    return (
        ap["index"] != 0 and not ap["data"].get("is_stopby") and not ap.get("is_return")
        and (not stop_popup or ap["index"] != stop_popup["index"])
    )


def _intro_cue_walk_frames(popups: List, audio_cues: Dict, config: Dict, fps: int) -> int:
    """Frames before the walk sets off when the narration has cues: the intro's length, or the {start} cue."""
    first = popups[0] if popups else None
    if first:
        intro_freeze = _DEFAULT_INTRO_FREEZE_SECONDS
        if "freeze_seconds" in first:
            intro_freeze = max(float(first["freeze_seconds"]), tuning.POPUP_MIN_DISPLAY_SECONDS)
        clean_hold = min(
            intro_freeze * _INTRO_CLEAN_HOLD_FRACTION_OF_FREEZE,
            OverviewSettings(config).timing("intro_clean_hold_seconds"),
        )
        return intro_frame_count(
            intro_freeze, clean_hold, max(1, int(tuning.POPUP_FADE_SECONDS * fps)), fps,
            start_cue_sec=audio_cues.get("start"),
        )
    if audio_cues.get("start") is not None:
        cue_frames = int(round(audio_cues["start"] * fps))
        cap_frames = int(round(_MAX_INTRO_WALK_START_SECONDS * fps))
        return max(0, min(cue_frames, cap_frames))
    return 0


def _cue_walk_timing(popups: List, audio_cues: Dict, config: Dict, fps: int, num_frames: int) -> Tuple[int, int]:
    """(walk_start_frames, num_frames) once the narration's {start}/{n}/{end} cues (seconds of the real audio, see
    overview_timing.py) are taken in. Nothing is sped up to make the video match the length of the voice."""
    walk_start_frames = _intro_cue_walk_frames(popups, audio_cues, config, fps)
    needed = animation_frames(audio_cues, walk_start_frames, fps)
    if needed and "end" in audio_cues and not any(str(k).isdigit() for k in audio_cues):
        # No stop cues (a one-line script): the whole walk fits {start}…{end}, as in the course style.
        num_frames = max(_MIN_OVERVIEW_FRAMES, needed)
    else:
        num_frames = max(num_frames, needed)
    logger.info(
        "Overview follows its narration cues %s: walk starts at %.1fs and takes %.1fs.",
        sorted(audio_cues), walk_start_frames / fps, num_frames / fps,
    )
    return walk_start_frames, num_frames


def _overview_endpoint_labels(out_dir: Path) -> Tuple[str, str]:
    """The start/end names: the nearest job_config.json's own start_point/end_point labels, else the localized ones."""
    _vt = video_text.current_labels()
    start_label, end_label = _vt["overview_start"], _vt["overview_end"]
    for ancestor_dir in [out_dir] + list(out_dir.parents):
        potential_path = ancestor_dir / "job_config.json"
        if potential_path.exists():
            try:
                with open(potential_path, "r", encoding="utf-8") as f:
                    job_data = json.load(f)
                    start_label = job_data.get("start_point", {}).get("label", start_label)
                    end_label = job_data.get("end_point", {}).get("label", end_label)
            except Exception as exc:
                logger.info("Could not read the start and end names (%s).", exc)
            break
    return start_label, end_label


def _clean_labels(labels: List, points: List, start_label, end_label) -> List:
    cleaned_labels = []
    for i, lbl in enumerate(labels):
        if i == 0:
            cleaned_labels.append(start_label)
        elif i == len(points) - 1:
            cleaned_labels.append(end_label)
        else:
            cleaned_labels.append(video_text.strip_waypoint_prefixes(lbl) if lbl else None)
    return cleaned_labels


def _route_latlon_samples(smooth_path, extent, w: int, h: int):
    """[NOTE] Stashed for _render_ending_highlight, which redraws the route on its own close-up tile (another
    extent): reprojected from this animated path's pixels via THIS render's extent, the only one they mean anything
    against. None without an extent (the highlight then draws no line)."""
    if extent is None:
        return None
    return [
        RouteGeometryProcessor.pixel_to_latlon(p[0], p[1], extent, w, h)
        for p in smooth_path[:: max(1, len(smooth_path) // _ROUTE_LATLON_SAMPLE_STRIDE)]
    ]


def _build_active_popups(points: List, popups: List, cleaned_labels: List) -> List[Dict]:
    return [
        {
            "x": points[i][0],
            "y": points[i][1],
            "data": popups[i],
            "label": cleaned_labels[i],
            "index": i,
        }
        for i in range(len(points))
        if popups and popups[i] is not None
    ]


def _reproject_popups(active_popups: List[Dict], extent, w: int, h: int) -> None:
    """[NOTE] points[i] is the nearest point on the RECORDED TRACK, which is visibly off for a stop-by seen from a
    distance and measurably off even for a visited waypoint (sparse or road-snapped track). Each waypoint's own
    lat/lng (render_step.py's route_popups) is reprojected onto this same background so it sits where it really is."""
    for ap in active_popups:
        lat, lng = ap["data"].get("lat"), ap["data"].get("lng")
        if lat is None or lng is None:
            continue
        px, py = RouteGeometryProcessor.project_latlon_to_pixel(lat, lng, extent, w, h)
        ap["x"], ap["y"] = px, py


def _number_popups(active_popups: List[Dict], points: List) -> None:
    """1-based visit order for each pin; the start (index 0) and stop-bys take no number (they show "S" / "+1"), and
    a return stop shows the number of the stop it comes back to — only the course overview times it, on that number said again.
    Matches the map editor's own MapArea.tsx normalIndex."""
    order = 0
    popup_places = [ap["data"] for ap in active_popups]
    for seq, ap in enumerate(active_popups):
        # The walker passes every stop-by, connected or not (route_inputs.stop_is_numbered is the same rule).
        if ap["data"].get("is_stopby") or ap["index"] == 0:
            ap["order"] = order  # not incremented, but never missing for a generic ap["order"] read
            continue
        back = returns_to(popup_places, seq) if ap["index"] != len(points) - 1 else None
        if back is not None:
            ap["is_return"] = True
            ap["order"] = active_popups[back]["order"]
            continue
        order += 1
        ap["order"] = order


def _apply_job_overrides(active_popups: List[Dict], job_waypoints: List[Dict]) -> None:
    """[NOTE] job_config's "waypoints" lines up 1:1, in order, with active_popups (both include start and end), so
    they are zipped by enumerate() position — NOT by popup["index"], which is a position in the animated path."""
    for i, popup in enumerate(active_popups):
        if i >= len(job_waypoints):
            continue
        jw = job_waypoints[i]
        if "image_display" in jw and popup["data"].get("image_display", "box") == "box":
            popup["data"]["image_display"] = jw["image_display"]
        if "popup_video" in jw and not popup["data"].get("popup_video"):
            popup["data"]["popup_video"] = jw["popup_video"]
        # Waypoints flow through by default; "freeze_frame": true opts one back into the held-frame arrival pause.
        if "freeze_frame" in jw:
            popup["data"]["freeze_frame"] = bool(jw["freeze_frame"])


def _set_cue_waits(active_popups: List[Dict], stop_popup: Optional[Dict], audio_cues: Dict, config: Dict, fps: int) -> None:
    # A cue at the start of a sentence: the walker waits at that stop a moment (popup fading in) to stay in step.
    wait_tags = OverviewSettings(config).cue_wait_tags
    wait_frames = int(fps * OverviewSettings(config).timing("cue_wait_seconds"))
    for ap in active_popups:
        numbered = _is_numbered_stop(ap, stop_popup)
        cue_wait = (
            wait_frames if audio_cues and numbered and str(ap.get("order")) in wait_tags
            and str(ap.get("order")) in audio_cues else 0
        )
        # A {go} after the stop's cue: the walker stops for the whole description ({n} to {go}), then heads on.
        arrive_at = audio_cues.get(str(ap.get("order")))
        depart_at = audio_cues.get(f"go{ap.get('order')}")
        if numbered and arrive_at is not None and depart_at is not None and depart_at > arrive_at:
            cue_wait = int(round((depart_at - arrive_at) * fps))
        # "Pause at Location" off: the walker walks on while the voice keeps talking.
        no_pause = not ap["data"].get("pause_at_waypoint", True)
        if no_pause:
            cue_wait = 0
        PlaceTiming.stamp(ap, cue_wait_frames=cue_wait, no_pause=no_pause)


def _cap_legs(walk: _Walk, active_popups: List[Dict], cap_frames: int, fps: int) -> _Walk:
    """No leg between two waypoints (start and end included) animates for longer than cap_frames: a longer one is
    played faster."""
    if cap_frames <= 0:
        return walk
    n = walk.scale.num_frames
    marks = [0, n - 1] + [
        min(n - 1, _estimate_frame(walk.scale, ap["index"]))
        for ap in active_popups
        if ap["index"] != 0 and not ap["data"].get("is_stopby")
    ]
    capped, capped_cum = cap_segments(walk.arr, walk.scale.cum_smooth_dist, marks, cap_frames)
    if len(capped) == n:
        return walk
    logger.info(
        "Overview legs capped at %.0fs: walk %.1fs -> %.1fs.",
        cap_frames / fps, n / fps, len(capped) / fps,
    )
    return walk.with_path(capped, capped_cum)


def _hold_frames(ap: Dict, fps: int, post_arrival_hold_seconds: float) -> int:
    """Frames a popup that freezes the map (or a stop-by batch) adds ahead of the stops after it."""
    group = known(CardState.from_popup(ap).stopby_group) or []
    if not (ap["data"].get("freeze_frame", False) or group):
        return known(PlaceTiming.from_popup(ap).cue_wait_frames, 0)  # the wait at a cued stop
    held = min(len(group), tuning.STOPBY_BATCH_MAX_HELD)
    return int(fps * (
        float(post_arrival_hold_seconds)
        + max(float(ap["data"].get("freeze_seconds", 4.0)), tuning.POPUP_MIN_DISPLAY_SECONDS)
        + held * tuning.STOPBY_BATCH_SECONDS
    ))


def _start_batch_frames(start_popup: Optional[Dict], fps: int) -> int:
    """Frames the start popup's stop-by batch holds before the walk."""
    if not start_popup:
        return 0
    return int(
        fps * min(len(known(CardState.from_popup(start_popup).stopby_group) or []), tuning.STOPBY_BATCH_MAX_HELD)
        * tuning.STOPBY_BATCH_SECONDS
    )


def _warped_total_frames(
    walk: _Walk, natural_frames: Dict, target_frames: Dict, audio_cues: Dict, fps: int, cap_frames: int,
    room: int, lead_frames: int,
) -> int:
    """Length of the retimed walk; lead_frames is everything written before it that the {end} cue counts."""
    # The last leg (after the last stop) is capped too: the walk ends at most one cap after it.
    total_out = min(room, max(target_frames.values()) + (cap_frames or room) + 1)
    if audio_cues.get("end") is not None:
        # The way back ends when the voice gets there (the ending then plays over the closing line).
        end_in_walk = int(round(audio_cues["end"] * fps)) - lead_frames
        total_out = max(max(target_frames.values()) + MIN_STOP_GAP_FRAMES, min(room, end_in_walk))
    # The way back is never cut shorter than its natural pace sped up MAX_WALK_SPEEDUP times (and one leg cap): a
    # voice that got there early leaves the ending to absorb it, not a walker that jumps home in a few frames.
    last_n = max(target_frames, key=target_frames.get)
    natural_back = len(walk.arr) - 1 - natural_frames[last_n]
    min_back = int(natural_back / MAX_WALK_SPEEDUP)
    if cap_frames:
        min_back = min(min_back, cap_frames)
    return max(total_out, target_frames[last_n] + min_back)


def _retime_to_cues(
    walk: _Walk, active_popups: List[Dict], start_popup: Optional[Dict], stop_popup: Optional[Dict],
    audio_cues: Dict, walk_start_frames: int, num_frames: int, fps: int, cap_frames: int,
    post_arrival_hold_seconds: float,
) -> _Walk:
    """Retime the walk so each stop is reached when its cue is spoken: the traveler speeds up / slows down between
    stops (route shape kept)."""
    natural_frames = {
        ap["order"]: _estimate_frame(walk.scale, ap["index"])
        for ap in active_popups
        if _is_numbered_stop(ap, stop_popup)
    }
    hosts = [
        (_estimate_frame(walk.scale, ap["index"]), _hold_frames(ap, fps, post_arrival_hold_seconds))
        for ap in active_popups
        if ap["index"] != 0 and (not stop_popup or ap["index"] != stop_popup["index"])
        and known(CardState.from_popup(ap).stopby_host) is None
    ]
    hold_before = {n: sum(h for f, h in hosts if f < frame) for n, frame in natural_frames.items()}
    start_batch = _start_batch_frames(start_popup, fps)
    # The leg cap shortened the natural path, but each cued stop still has its own time (and is itself no more
    # than one cap after the last): the walk may be stretched back out to the length the cues need.
    room = max(len(walk.arr), num_frames)
    target_frames = stop_targets(
        natural_frames, audio_cues, walk_start_frames + start_batch, fps,
        room, holds=hold_before, cap_frames=cap_frames or None,
        min_leg_frames=int(fps * tuning.OVERVIEW_MIN_LEG_SECONDS),
    )
    if not target_frames:
        return walk
    total_out = _warped_total_frames(
        walk, natural_frames, target_frames, audio_cues, fps, cap_frames, room,
        walk_start_frames + start_batch + sum(h for _, h in hosts),
    )
    xs, ys = warp_controls(natural_frames, target_frames, total_out, len(walk.arr))
    smooth_path, cum_smooth_dist = warp_path(walk.arr, walk.scale.cum_smooth_dist, xs, ys, out_len=total_out)
    logger.info(
        "Overview stops retimed to cues: %s.",
        ", ".join(f"#{n} {natural_frames[n] / fps:.1f}s->{t / fps:.1f}s" for n, t in target_frames.items()),
    )
    return walk.with_path(smooth_path, cum_smooth_dist)


def _expected_frame(arr: np.ndarray, px: float, py: float, search_from: int, search_to: int) -> int:
    window = arr[search_from:search_to + 1]
    if len(window) == 0:
        return search_from
    dists = np.hypot(window[:, 0] - px, window[:, 1] - py)
    return search_from + int(np.argmin(dists))


def _match_expected_frames(active_popups: List[Dict], walk: _Walk) -> None:
    """Each waypoint's own true position in the path's time-sequence ("expected_frame"), not just "is the dot
    pixel-close to this pin now", which a route that loops back near a pin before reaching it would satisfy far too
    early. _estimate_frame (distance-based, immune to self-crossing) picks the anchor; the nearest-XY search only
    fine-tunes within a small window around it — an open-ended forward search grabbed a closer-but-wrong later
    crossing (waypoint 7's card showing while the traveler passed the END pin first). Never before the previous
    waypoint's own match."""
    n = walk.scale.num_frames
    last_matched_frame = 0
    search_margin = max(
        _EXPECTED_FRAME_SEARCH_MARGIN_MIN_FRAMES,
        int(n * _EXPECTED_FRAME_SEARCH_FRACTION),
    )
    for ap in active_popups:
        if ap["index"] == 0:
            PlaceTiming.stamp(ap, expected_frame=0)
            continue
        est = max(last_matched_frame, min(n - 1, _estimate_frame(walk.scale, ap["index"])))
        window_from = max(last_matched_frame, est - search_margin)
        window_to = min(n - 1, est + search_margin)
        ef = _expected_frame(walk.arr, ap["x"], ap["y"], window_from, window_to)
        PlaceTiming.stamp(ap, expected_frame=ef)
        last_matched_frame = ef


def _set_leg_display_seconds(active_popups: List[Dict], stop_popup: Optional[Dict], fps: int) -> None:
    """A flow-through popup lasts from its own expected frame to the next waypoint's (not a fixed freeze_seconds
    regardless of the leg), so "2 to 3" shows popup 2 until 3 is reached."""
    triggerable = [
        ap for ap in active_popups
        if ap["index"] != 0 and (not stop_popup or ap["index"] != stop_popup["index"])
    ]
    triggerable.sort(key=lambda ap: PlaceTiming.from_popup(ap).expected_frame)
    stop_expected_frame = PlaceTiming.from_popup(stop_popup).expected_frame if stop_popup else None
    min_leg_frames = int(fps * max(_MIN_LEG_DISPLAY_SECONDS, tuning.POPUP_MIN_DISPLAY_SECONDS))
    # Capped at POPUP_FREEZE_SECONDS_MAX like every other popup duration: the last stop before a long return leg
    # would otherwise show its card across that whole stretch.
    max_leg_frames = int(fps * tuning.POPUP_FREEZE_SECONDS_MAX)
    for i, ap in enumerate(triggerable):
        this_frame = PlaceTiming.from_popup(ap).expected_frame
        next_frame = (
            PlaceTiming.from_popup(triggerable[i + 1]).expected_frame
            if i + 1 < len(triggerable)
            else stop_expected_frame
        )
        if next_frame is not None:
            raw_gap = next_frame - this_frame
            PlaceTiming.stamp(ap, leg_display_seconds=min(max_leg_frames, max(min_leg_frames, raw_gap)) / fps)


def _set_cue_frames(active_popups: List[Dict], stop_popup: Optional[Dict], audio_cues: Dict, fps: int) -> None:
    for ap in active_popups:
        seconds = audio_cues.get(str(ap.get("order")))
        numbered = _is_numbered_stop(ap, stop_popup)
        cue_frame = int(round(seconds * fps)) if numbered and seconds is not None else None
        depart = audio_cues.get(f"go{ap.get('order')}")
        depart_frame = (
            int(round(depart * fps)) if cue_frame is not None and depart is not None
            and depart > seconds else None
        )
        if PlaceTiming.from_popup(ap).no_pause and not known(CardState.from_popup(ap).stopby_group):
            depart_frame = None  # "Pause at Location" off: no hold until {go}
        PlaceTiming.stamp(ap, cue_frame=cue_frame, depart_frame=depart_frame)


def _standing_cards(start_popup: Optional[Dict], stop_popup: Optional[Dict]) -> List[Dict]:
    """The intro's cards that stay on screen when the walk starts: the start's and the end's, at their spots."""
    return [p for p in (start_popup, stop_popup) if p and known(CardSpot.from_popup(p).stay_box)]


def _spots_decided(popup: Dict) -> bool:
    """_ov_layout_stay_cards has been over this popup: it has a card spot, or shows its pin only."""
    spot = CardSpot.from_popup(popup)
    return bool(known(spot.stay_box) or spot.no_card)


def _intro_freeze_seconds(start_popup: Dict) -> float:
    if "freeze_seconds" not in start_popup["data"]:
        return _DEFAULT_INTRO_FREEZE_SECONDS
    # Floored like every other freeze_seconds read (card_stage.py), which this raw job_config value bypasses.
    return max(float(start_popup["data"]["freeze_seconds"]), tuning.POPUP_MIN_DISPLAY_SECONDS)
