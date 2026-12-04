"""GeoJsonLayer-driven walking leg rendering: the RESIDENTIAL/leg clip (chase
camera, turn-by-turn HUD banner + distance/time card, stop-by photo moments).

A self-contained, plain-argument function — no RouteAnimator/job_config
coupling. Its pieces live beside it: pin_icons.py (pins and labels),
leg_camera.py (framing/projection), leg_hud.py (HUD), stopby_pause.py (a
stop-by's photo moment). See
recorder.py/renderer.py for the sibling DRIVING-mode (vehicle scenegraph)
pipeline this deliberately does not touch.
"""

from __future__ import annotations

import asyncio
import base64
import bisect
import json
import math
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd
import pydeck as pdk

from services import tuning, video_text
from services.logger.progress import tracker
from services.projectfiles import write_json_atomic
from services.vdoprocessing.cliptiming import write_audio_offset
from services.vdoprocessing.route_inputs import is_stopby_label

from .common import MAPBOX_API_KEY, logger
from .geomath import cumulative_distance_km, haversine_km
from .httpserver import start_local_server
from .popupsequence import _wait_for_paint
from .recorder import _route_gradient_feature, _route_linestring_feature
from .frame_sink import FrameSink
from .elevation import leg_segment_colors, profile_card, quantize, usable_heights
from .routedata import interpolate_route_data, patch_pydeck_html
from .leg_camera import (
    _LEG_TOP_MARGIN_PX, _ease_in_out_cubic, _fit_view_for_path, _framed_points, _leg_bottom_margin_px, _view_keeping_pin,
    _clear_card_spot, _project_lonlat_to_px, _recenter_view_for_target_px,
)
from .leg_hud import (
    compass_svg, _DEFAULT_MODE_HUD, _MODE_HUD, _css_rgba, _heading_label,
    _hud_css, _hud_text, _localized_hud, _remaining_minutes, _walk_headings,
)
from .pin_icons import (
    _DEST_PIN_URL, _START_PIN_URL, _TEARDROP_PIN_H, _TEARDROP_PIN_W, LabelSpace, _label_pill_layer, _landmark_layers,
    _leg_pin_url,
)
from .ripple import Ring, ripple_frame
from .stopby_pause import _FRAME_SHOT, _play_stopby_photo_pause, screen_props
from .themed_leg import ThemedLegHud


def _piece_lead(start_cues, piece: int) -> float:
    """The {start} cue of narration piece `piece`: `start_cues` is one per piece, or a single value for the first."""
    if isinstance(start_cues, (list, tuple)):
        value = start_cues[piece] if piece < len(start_cues) else None
    else:
        value = start_cues if piece == 0 else None
    return float(value or 0.0)


def _leg_bands(themed: Optional[ThemedLegHud], output_size, bottom_reserve_px: float) -> Tuple[float, float]:
    """(top, bottom) px a leg's camera keeps clear of the route: the HUD's cards, whichever design they are."""
    bands = _LEG_TOP_MARGIN_PX, _leg_bottom_margin_px(bottom_reserve_px)
    return themed.margins(output_size, *bands) if themed else bands


def _segment_plan(df_raw, leg_dist_km, landmarks, total_seconds):
    """[(last raw point index, seconds)] for a leg cut at a stop-by, from each landmark's own `walk_seconds` (the
    last piece gets what is left of `total_seconds`). None when the leg has no cut, a landmark has no time, or the
    stop-bys don't come in route order - the leg then walks at one speed.

    Every landmark that `walk_seconds` was planned for counts, connected or not: a stop-by near the route cuts the
    leg too (the pip beat), and leaving it out made the whole leg one speed, so the cut fell wherever the walker
    happened to be and each piece's narration no longer matched its walk (leg_pieces then padded the gap with a
    frozen frame - 7 s on one leg of tomogashimashuhen)."""
    if not landmarks or total_seconds is None:
        return None
    stops = [
        lm for lm in landmarks
        if lm.get("walk_seconds") is not None and lm.get("popup_image") and lm.get("pops_after") is None
        and lm.get("lat") is not None and lm.get("lon") is not None
    ]
    if not stops or any(lm.get("walk_seconds") is None for lm in stops):
        return None
    plan, prev_idx, used = [], 0, 0.0
    for lm in stops:
        sq = (df_raw["lat"] - lm["lat"]) ** 2 + (df_raw["lon"] - lm["lon"]) ** 2
        idx = int(sq.idxmin())
        if idx <= prev_idx:
            return None
        plan.append((idx, float(lm["walk_seconds"])))
        prev_idx, used = idx, used + float(lm["walk_seconds"])
    last = max(1.0, float(total_seconds) - used)
    plan.append((len(df_raw) - 1, last))
    return plan


def _piece_of(i: int, entry: tuple) -> int:
    """`entry`'s true narration piece: its own tag (4th element) if tagged, else its position -
    true only for an untouched seed plan, where position already equals piece."""
    return entry[3] if len(entry) > 3 else i


def _wait_view_plan(df_raw, leg_dist_km, plan, landmarks, start_cue_seconds=None):
    """Splits `plan` ([(last raw index, seconds)], one segment per narration piece) so the walker reaches each
    {view wait} street view when the voice gets to its {view}, stands still until {/view}, then walks on: the
    walk loses that hold, so the piece keeps its length. A cue that comes before the walker could get there
    (e.g. at the start of the script) walks there at the piece's own pace and waits from then on.
    Returns (plan, [(walk seconds at the spot, card, hold seconds)], held seconds). A wait that doesn't fit its
    piece (spot out of order, or too late) stays a plain {view}. Cue times are voice seconds; the first piece's
    walk only starts at its {start} cue (`start_cue_seconds`), so they are counted from there."""
    waits = sorted(
        (lm for lm in landmarks or [] if lm.get("wait") and lm.get("show_seconds") is not None),
        key=lambda lm: (lm["piece"], lm["show_seconds"]),
    )
    if not waits:
        return plan, [], 0.0
    out, spots, held, walked, start_idx = [], [], 0.0, 0.0, 0
    for piece, (end_idx, seconds) in enumerate(plan):
        idx, used = start_idx, 0.0  # used: this piece's voice seconds already spent walking or waiting
        lead = _piece_lead(start_cue_seconds, piece)
        for lm in (w for w in waits if w["piece"] == piece):
            show, hide = float(lm["show_seconds"]) - lead, float(lm["hide_seconds"]) - lead
            seg = df_raw.iloc[idx + 1 : end_idx]
            if seg.empty or hide > seconds - 0.5:
                continue
            spot = int(((seg["lat"] - lm["lat"]) ** 2 + (seg["lon"] - lm["lon"]) ** 2).idxmin())
            span_km = leg_dist_km[end_idx] - leg_dist_km[idx]
            pace = (seconds - used) * (leg_dist_km[spot] - leg_dist_km[idx]) / span_km if span_km > 0 else 0.0
            walk = max(show - used, min(pace, (hide - used) / 2), 0.5)
            hold = hide - used - walk
            if hold < 1.0:
                continue
            # {view wait slow}: this stretch eases into the spot (routedata.arrival_time_fraction), still arriving on the cue.
            out.append(
                (spot, walk, tuning.VIEW_WAIT_SLOW_SECONDS, piece) if lm.get("wait_slow") else (spot, walk, 0.0, piece)
            )
            walked += walk
            spots.append((walked, lm, hold))
            idx, used, held = spot, hide, held + hold
        out.append((end_idx, seconds - used, 0.0, piece))
        walked += seconds - used
        start_idx = end_idx
    return out, spots, held


def _paced_plan(leg_dist_km, plan, spans, start_cue_seconds=None, slow=0.5, fast=1.6):
    """{slow} / {fast} / {stop} … {/…} spans ([(piece, kind, start, end)] in voice seconds) applied to `plan`
    ([(last raw index, seconds)], one entry per narration piece): inside each piece the walker covers distance at
    `slow` / `fast` times its other pace and stands still in a {stop}; every piece still ends where and when it
    did, so arrivals stay on their cues. Returns (plan, [(walk seconds, "stop", hold seconds)], held seconds).
    Cue times count from the piece's voice; the first piece's from its {start} cue (`start_cue_seconds`)."""
    weight = {"slow": slow, "fast": fast, "stop": 0.0}
    out, stops, held, walked, start_idx = [], [], 0.0, 0.0, 0
    for piece, (end_idx, seconds) in enumerate(plan):
        lead = _piece_lead(start_cue_seconds, piece)
        own = []  # [(start, end, weight)] inside 0 … seconds
        for p, kind, a, b in spans:
            a, b = max(0.0, a - lead), min(seconds, b - lead)
            if p == piece and b > a and not (kind == "stop" and b - a < tuning.PACE_MIN_STOP_SECONDS):
                own.append((a, b, weight[kind]))
        edges = sorted({0.0, seconds, *(t for a, b, _ in own for t in (a, b))})
        parts = [(a, b, next((w for s, e, w in own if s <= a and b <= e), 1.0)) for a, b in zip(edges, edges[1:])]
        total = sum((b - a) * w for a, b, w in parts)
        if not own or total <= 0:
            out.append((end_idx, seconds, 0.0, piece))
            walked, start_idx = walked + seconds, end_idx
            continue
        d0, d1 = leg_dist_km[start_idx], leg_dist_km[end_idx]
        prev, covered, pending = start_idx, 0.0, 0.0
        for a, b, w in parts:
            if w == 0.0:
                stops.append((walked + pending, "stop", b - a))
                held += b - a
                continue
            covered += (b - a) * w
            pending += b - a
            idx = min(end_idx, bisect.bisect_left(leg_dist_km, d0 + (d1 - d0) * covered / total))
            if prev < idx:
                out.append((idx, pending, 0.0, piece))
                walked, prev, pending = walked + pending, idx, 0.0
        if prev < end_idx or pending:  # the piece's last walk must still end on its own point
            last_s = out.pop()[1] if prev > start_idx else 0.0
            out.append((end_idx, last_s + pending, 0.0, piece))
            walked += pending
        start_idx = end_idx
    return out, stops, held


def _joined_zoom(fit: float, prev: float) -> float:
    """The zoom of a leg that carries on from the one before: `prev` (a pure slide) while the leg fits at it and is
    not too small (within tuning.LEG_KEEP_ZOOM_SLACK of `fit`), else the leg's own `fit`."""
    return prev if fit - tuning.LEG_KEEP_ZOOM_SLACK <= prev <= fit else fit


def _stops_passed(banner_pass: List[int], index: int) -> int:
    """How many stop-bys the walk has left behind at frame `index`; `banner_pass`: the frame that reaches each. On
    that frame (and while its photo holds the walk there) the next-stop card still names it."""
    return bisect.bisect_left(banner_pass, index)


def _banner_window(stop_items: List[int], last_item: int, passed: int) -> Tuple[int, int]:
    """(first, last) banner item shown with `passed` stop-bys left behind; `stop_items`: the stop-bys' items."""
    first = stop_items[passed - 1] if passed else 0
    return first, stop_items[passed] if passed < len(stop_items) else last_item


def _glide_seconds(from_zoom: float, to_zoom: float) -> float:
    """How long a leg that carries on from the one before takes to move into its own framing."""
    wanted = abs(to_zoom - from_zoom) * tuning.LEG_GLIDE_SECONDS_PER_ZOOM
    return min(tuning.LEG_GLIDE_MAX_SECONDS, max(tuning.LEG_CONTINUE_GLIDE_SECONDS, wanted))


def _glide_view(start, end, t: float) -> tuple:
    """The (lon, lat, zoom) a share `t` of the way from view `start` to view `end`. The centre moves in step with
    the map's scale, so a point seen in both stays on screen all the way: moved evenly, it left the frame while the
    camera was still zoomed in."""
    zoom = start[2] + (end[2] - start[2]) * t
    a, b = 2.0 ** -start[2], 2.0 ** -end[2]
    moved = (2.0 ** -zoom - a) / (b - a) if abs(b - a) > 1e-12 else t
    return start[0] + (end[0] - start[0]) * moved, start[1] + (end[1] - start[1]) * moved, zoom


def _piece_glide(start, fit, frames: int) -> list:
    """The camera's (lon, lat, zoom) per frame from `start` into the next stop-by piece's `fit` framing: a straight
    eased glide, zooming only as far as _joined_zoom needs."""
    end = (fit[0], fit[1], _joined_zoom(fit[2], start[2]))
    steps = (_ease_in_out_cubic((i + 1) / frames) for i in range(frames))
    return [tuple(a + (b - a) * t for a, b in zip(start, end)) for t in steps]


_PILL_PX = 34  # how tall a place name pill is drawn


def _prior_trail_opacity(frame: int, frames: int) -> float:
    """How visible the leg before's line is on glide frame `frame` (0-based) of `frames`: whole while the camera
    sets off, then fading out over the glide's last LEG_PRIOR_TRAIL_FADE_SHARE, gone on its last frame."""
    left = 1.0 - (frame + 1) / max(1, frames)
    return min(1.0, max(0.0, left / tuning.LEG_PRIOR_TRAIL_FADE_SHARE))


def _pill_opacity(pill, other, view, output_size) -> float:
    """How visible `pill` may be beside `other` (each a _label_pill_layer data entry) under camera `view`
    (lon, lat, zoom, pitch): gone where their boxes touch, whole from 4 px apart (placed pills keep 6)."""
    boxes = []
    for entry in (pill, other):
        x, y = _project_lonlat_to_px(
            entry["lon"], entry["lat"], view[0], view[1], view[2], output_size, pitch=view[3])
        w = entry["icon"]["width"] * _PILL_PX / entry["icon"]["height"]
        x, y = x + entry["offset"][0], y + entry["offset"][1]
        boxes.append((x - w / 2, y - _PILL_PX / 2, x + w / 2, y + _PILL_PX / 2))
    (ax0, ay0, ax1, ay1), (bx0, by0, bx1, by1) = boxes
    return min(1.0, max(0.0, max(bx0 - ax1, ax0 - bx1, by0 - ay1, ay0 - by1) / 4))


def _opening_marker_px(start_lonlat, opening_view: Optional[Dict], output_size):
    """Where the opening photo card's leader points: the start pin under the leg before's last camera, or None (the
    frame's centre) for a leg that opens centred on its start."""
    if not opening_view:
        return None
    return _project_lonlat_to_px(
        *start_lonlat, opening_view["lon"], opening_view["lat"], opening_view["zoom"], output_size,
        pitch=opening_view["pitch"],
    )


def _at_points_plan(df_raw, leg_dist_km, plan, at_cues, start_cue_seconds=None, stands=()):
    """{at N} cues ([(piece, voice seconds, turn number N)], see narration_step.at_spans) applied to `plan`
    ([(last raw index, seconds)], one entry per narration piece): splits the piece so the walker is at the leg's
    Nth turn (services.localization.leg_script.leg_turns, 1-indexed) exactly when the voice reaches that cue,
    rushing ahead of the piece's own pace if it must - every piece still ends where and when it did. A cue whose
    turn index is out of range, or whose target point/time doesn't fall strictly between the piece's own start
    and end (or an earlier {at} cue already placed in it), is skipped (logged) rather than rushed anyway. Cue
    times are voice seconds; the first piece's walk only starts at its {start} cue (`start_cue_seconds`).
    {at N%} (N the string "N%"): the point N% of the piece's distance along, from its start to its stop."""
    if not at_cues:
        return plan
    from services.localization.leg_script import leg_turns

    turns = leg_turns(df_raw[["lat", "lon"]].values.tolist())["turns"]
    by_piece: Dict[int, list] = {}
    for piece, seconds, n in at_cues:
        by_piece.setdefault(piece, []).append((seconds, n))
    bounds: Dict[int, list] = {}  # piece -> [first raw index, last raw index]
    prev = 0
    for i, entry in enumerate(plan):
        bounds.setdefault(_piece_of(i, entry), [prev, entry[0]])[1] = entry[0]
        prev = entry[0]
    out, start_idx = [], 0
    walked, piece_from = 0.0, {}  # walk seconds so far; where each piece's walk began
    for i, entry in enumerate(plan):
        end_idx, seconds = entry[0], entry[1]
        piece = _piece_of(i, entry)
        lead = _piece_lead(start_cue_seconds, piece)
        idx, used = start_idx, 0.0
        # Cue times count from the piece's voice, but an earlier {slow}/{fast}/{stop} split the piece into several entries
        # and a {stop} hold is voice time outside `plan`: take both off, or the cue lands late / "doesn't fit".
        origin = piece_from.setdefault(piece, walked)
        elapsed = walked - origin + sum(h for w, _, h in stands if origin - 1e-6 <= w <= walked + 1e-6)
        walked += seconds
        for cue_seconds, n in sorted(by_piece.get(piece, []), key=lambda c: c[0]):
            target_t = cue_seconds - lead - elapsed
            percent = float(n[:-1]) if isinstance(n, str) else None
            valid = 0 < percent < 100 if percent is not None else 1 <= n <= len(turns)
            if not valid or not (used < target_t < seconds):
                logger.info("Leg's {at %s} cue doesn't fit its piece; skipped.", n)
                continue
            if percent is not None:
                a, b = bounds[piece]
                target_idx = bisect.bisect_left(leg_dist_km, leg_dist_km[a] + (leg_dist_km[b] - leg_dist_km[a]) * percent / 100)
            else:
                turn = turns[n - 1]
                seg = df_raw.iloc[idx + 1 : end_idx]
                if seg.empty:
                    continue
                target_idx = int(((seg["lat"] - turn["lat"]) ** 2 + (seg["lon"] - turn["lon"]) ** 2).idxmin())
            if not idx < target_idx < end_idx:
                logger.info("Leg's {at %s} cue is behind an earlier one or past its stop; skipped.", n)
                continue
            out.append((target_idx, target_t - used, 0.0, piece))
            idx, used = target_idx, target_t
        out.append((end_idx, seconds - used, 0.0, piece))
        start_idx = end_idx
    return out


def _quiet_card(lm: Dict) -> Dict:
    """Extra arguments for a stop-by (or closed place) with nothing to tell: its photo pops up as a card and fades,
    never fullscreen, the way a normal stop with no narration already behaves. Its leg is still cut."""
    if not lm.get("quiet"):
        return {}
    return {"pip_only": True, "hold_seconds": float(lm.get("freeze_seconds") or tuning.POPUP_MIN_DISPLAY_SECONDS)}


def _insert_stands(smooth_df, stands, fps):
    """{stop}: the walker's frame at each stand repeated for its hold, so everything timed per frame ({view} photos
    on the voice, cards, HUD) carries on while it stands. `stands`: [(walk seconds to the spot, "stop", hold seconds)]."""
    for walked_s, _, hold_s in sorted(stands, reverse=True):
        k = min(len(smooth_df) - 1, int(round(walked_s * fps)))
        held_rows = smooth_df.iloc[[k] * int(round(hold_s * fps))]
        smooth_df = pd.concat([smooth_df.iloc[: k + 1], held_rows, smooth_df.iloc[k + 1 :]], ignore_index=True)
    return smooth_df


def _pin_stop_number(pin: Optional[Dict], total_stops: Optional[int]) -> Optional[int]:
    """A leg pin's place in "Stop N of total": S is stop 1, E the last, a numbered glyph its own number."""
    glyph = (pin or {}).get("glyph")
    if glyph == "S":
        return 1
    if glyph == "E":
        return total_stops
    if is_stopby_label(glyph):  # int("+2") is 2, but a stop-by is no stop of the count
        return None
    try:
        return int(glyph)
    except (TypeError, ValueError):
        return None


def render_residential_leg_pydeck(
    leg_latlon: List[Tuple[float, float]],
    dest_label: str,
    output_path: str,
    mode: str = "walking",
    fps: int = 24,
    travel_speed_kmh: Optional[float] = None,
    target_duration_seconds: Optional[float] = None,
    output_size: Tuple[int, int] = (1920, 1080),
    mapbox_key: Optional[str] = None,
    map_style: str = "mapbox://styles/mapbox/outdoors-v12",
    follow_zoom: float = 19.0,
    follow_pitch: float = 0.0,
    arrive_threshold_m: float = 60.0,
    line_thickness: int = 8,
    walker_color: List[int] | None = None,
    upcoming_color: List[int] | None = None,
    landmarks: Optional[List[Dict]] = None,
    context_path: Optional[List[List[float]]] = None,
    arrival_hold_seconds: float = 2.0,
    route_chain: Optional[List[str]] = None,
    stopby_chain: Optional[List[List[Any]]] = None,
    topdown_transition_seconds: float = tuning.LEG_ZOOM_SECONDS,
    topdown_zoom_delta: float = 1.0,
    dest_popup_image: Optional[str] = None,
    dest_popup_freeze_seconds: Optional[float] = None,
    start_popup_image: Optional[str] = None,
    start_popup_freeze_seconds: Optional[float] = None,
    dest_popup_narration_seconds: Optional[float] = None,
    start_popup_narration_seconds: Optional[float] = None,
    start_cue_seconds: Optional[float] = None,
    piece_start_cues: Optional[List[Optional[float]]] = None,
    pace_cues: Optional[Dict] = None,
    at_cues: Optional[List[Tuple[int, float, int]]] = None,
    arrival_photo_hold_seconds: Optional[float] = None,
    arrival_wait_seconds: Optional[float] = None,
    dest_image_display: str = "cover",
    start_pin: Optional[Dict] = None,
    dest_pin: Optional[Dict] = None,
    total_stops: Optional[int] = None,
    stop_number: Optional[int] = None,
    hud_card_png: Optional[Callable[[float, float, bool, float], bytes]] = None,
    theme: Optional[str] = None,
    bottom_reserve_px: float = 0.0,
    arrival_slow_seconds: float = 0.0,
    leg_elevations: Optional[List[float]] = None,
    opening_photo: bool = True,
    opening_view: Optional[Dict] = None,
    end_view_path: Optional[str] = None,
    prior_trail: Optional[List[List[float]]] = None,
    hold_end_card: bool = False,
    themed: Optional[ThemedLegHud] = None,
    prior_pin: Optional[Dict] = None,
    prior_label: str = "",
    prior_line: bool = True,
    ripple_dest: bool = False,
) -> List[str]:
    """Renders one leg as a straight-down, locked-camera video with a live
    turn-by-turn HUD (destination banner + time/distance card) -- the
    GeoJsonLayer-route analogue of pydeckrecorder.recorder's driving-mode
    leg rendering, but with no vehicle scenegraph, and with actual
    on-screen HUD chrome recorder.py/renderer.py's driving path doesn't
    have. Unlike a chase camera, the view never re-centers on the walker:
    after the intro's zoom-in (see `topdown_transition_seconds` below) it
    stays fixed on a framing that fits the leg's whole path, and only the
    walker dot/trail/destination pin move within that fixed frame.

    `leg_latlon`: [(lat, lon), ...] this leg's raw route points -- drawn
    two-tone: `walker_color` (default blue) behind the walker, growing as
    the leg progresses, and `upcoming_color` (default grey, a neutral
    "guide line" for the not-yet-walked path ahead) for the remainder.

    `landmarks`: optional [{"lat", "lon", ("label"), ("connect_to_route"),
    ("popup_image"), ("freeze_seconds")}, ...] -- unnumbered brown markers
    for points the route passes near without stopping (e.g. a leg's
    merged-in stop-by waypoints), drawn statically. One with
    `connect_to_route` True AND a `popup_image` gets MORE than just the
    static dot, though -- mirroring the overview's own rule that a
    connectToRoute stop-by acts like a real waypoint rather than a silent
    pass-through pin: the moment the walker reaches it, the walk pauses,
    its own photo fades in fullscreen, holds for its (floored/capped)
    `freeze_seconds`, then shrinks back down and fades out right onto that
    marker's own on-screen position before the walk continues. One with a
    `popup_image` but `connect_to_route` False/absent (the route only
    passes NEAR it) gets a lighter touch instead: a small pip card pops in
    beside its marker as the walker nears it, holds, and fades back out --
    no fullscreen growth, no leg cut, since the walk never actually visits
    it (see `_play_stopby_photo_pause`'s `pip_only` path).

    `arrival_hold_seconds`: after the chase camera finishes traveling the
    leg, holds the final (arrived) frame on screen for this many extra
    seconds before the clip ends -- a plain freeze-frame so a viewer
    actually has time to register the destination and its marker rather
    than the clip cutting away the instant the walker arrives.

    `route_chain`: optional ["友ヶ島", "深山ノ鼻", "加太", ...] -- this leg's
    own place names in travel order (start through destination, minus its
    stop-bys). `stopby_chain`: those stop-bys as [name, index of the route_chain place they come before, lat, lon], drawn
    inline in the same banner (A → stop-by → B), lighter than the numbered places.
    Shown as a static breadcrumb pill in the
    top-left corner (e.g. "友ヶ島 → 深山ノ鼻 → 加太"), separate from the
    top-right destination banner, so a viewer can place this leg within
    the wider trip at a glance. Omit to leave the corner empty.

    `topdown_transition_seconds`/`topdown_zoom_delta`: each leg opens on a
    big establishing shot -- north-up bearing, zoomed out `topdown_zoom_delta`
    levels below the leg's own locked/fit-to-path zoom, centered exactly on
    the walker's starting marker -- then eases zoom/position in a bit, over
    `topdown_transition_seconds`, into that locked framing as the walker
    starts moving; the camera then stays there, unmoving, for the rest of
    the leg. It closes (after `arrival_hold_seconds`) with the reverse:
    the locked view eases back out to the same big establishing framing,
    centered on the destination marker. Since each leg is its own clip,
    cutting one leg's outro straight into the next leg's intro reads as the
    camera changing focus to a new stretch of road -- matching the
    reference video's tile-to-tile refocus beat between legs. Set
    `topdown_transition_seconds` to 0 to disable and render the leg at a
    constant locked view from the first frame, as before.

    `dest_popup_image`: this leg's destination waypoint's own popup photo
    (route2vdo.py passes it from render_step.py's `res_data["popups"][-1]`).
    When set, the clip OPENS on this photo full-bleed (covering the whole
    frame), then shrinks down to the normal small popup-card size and
    freezes there for `dest_popup_freeze_seconds` (floored/capped the same
    way every other popup's freeze_seconds is -- see tuning.
    POPUP_MIN_DISPLAY_SECONDS/POPUP_FREEZE_SECONDS_MAX) with the map's own
    marker + grey route guideline already visible behind/around the card --
    a "here's where you're headed" preview before the card fades and the
    top-down establishing shot (see `topdown_transition_seconds` above)
    zooms in toward the start marker and the walk begins. Skipped entirely
    (clip opens straight on the establishing shot) when there's no photo.

    `start_popup_image`: only ever set on the trip's very first leg (its
    departure is the trip's own true first waypoint, which is never
    anyone's destination and so never otherwise gets a residential popup
    moment — every other leg's departure IS the previous leg's destination,
    already previewed there via `dest_popup_image`). Gets the exact same
    fullscreen -> shrink-to-leader-card treatment as `dest_popup_image`
    (see `_play_leg_photo_card`, the shared implementation) and plays
    FIRST, right after the warm-up frame, before the destination preview.
    Skipped entirely when there's no photo.

    `dest_label`: the destination waypoint's display label for the banner.
    `mode`: one of _MODE_HUD's keys ("walking", "ferry", "driving",
    "airplane") -- drives the HUD's icon/label/banner-suffix AND (when
    `travel_speed_kmh` is left as None) the default pacing speed used to
    time the leg. An unrecognized mode falls back to walking's HUD chrome
    but keeps whatever `travel_speed_kmh` was actually passed.

    `target_duration_seconds`: overrides the VIDEO's own length (how long
    the camera actually takes to travel the leg), decoupling it from
    `travel_speed_kmh`/`total_leg_km` -- real routes range from a few
    meters to several kilometers per leg, and playing every one of them
    out at literal real-world walking/ferry pace would make some clips
    seconds long and others HOURS long. `travel_speed_kmh` still drives
    the HUD's own displayed remaining-time estimate (the real-world
    "X 分" a viewer would actually take), which is deliberately left
    independent of the animation's compressed playback length. Leave this
    None to fall back to real-world pacing (fine for a short/standalone
    leg, e.g. in an isolated test) -- route2vdo.py's real pipeline always
    passes this from the leg's own already-computed target duration.

    `dest_popup_narration_seconds`/`start_popup_narration_seconds`: the
    narration length of the destination/departure waypoint, passed by
    route2vdo.py. The arrival card (and each stop-by's, from its landmark's
    `narration_audio_seconds`) stays small until its voice is done, then grows
    fullscreen. The departure's is not used.

    `start_cue_seconds`: when the leg's narration carries a {start} cue, the
    second of the narration at which the walker should START moving. The
    narration then plays from the clip's first frame: if the opening (warm-up,
    photos, intro zoom) ends before that, its last frame is held until the
    cue; if it ends after, the narration is delayed by the difference. Left
    None, the narration is delayed by the whole opening so the voice starts
    with the walk. Either way the delay is written next to the clip as a
    `.timing.json` (see services/vdoprocessing/cliptiming.py) for the
    subtitle burn and final export to apply.

    `piece_start_cues`: the same per narration piece of a leg cut at stop-bys
    (the first equals `start_cue_seconds`): each later piece holds its opening's
    last frame until its own {start}.

    `arrival_photo_hold_seconds`: how long the at-arrival photo stays fullscreen
    AFTER it has finished growing. The clip's last frames are these, so the
    caller can dissolve them into the attraction video that follows: the photo
    grows to fullscreen first, then fades - the fade never overlaps the grow.
    Defaults to tuning.RESIDENTIAL_ARRIVAL_POPUP_HOLD_SECONDS (0).

    `arrival_wait_seconds`: the walker got to the destination before its
    narration ended. It stays put on the arrived map for this long (the voice
    finishing), and only then does the at-arrival photo start to grow. Left
    None, the old fixed pauses apply (tuning.RESIDENTIAL_ARRIVAL_FREEZE_SECONDS,
    `arrival_hold_seconds`).

    `dest_image_display`: the destination waypoint's `image_display` from
    job_config.json decides how its at-arrival photo ends: "pip" keeps a small
    card (no fullscreen), anything else ("cover"/"fullscreen") grows to
    fullscreen. Either way the clip then dissolves into the attraction video.

    Returns a LIST of output paths, not a single one -- normally just
    `[output_path]`, but a connected stop-by's fullscreen photo pause (see
    `landmarks` above) cuts the leg into an extra file right at its
    fullscreen beat, so a leg with one or more of those produces that many
    additional paths, all still using `output_path`'s own filename with a
    "_cont{n}" suffix so downstream (audio mux, subtitles, timeline) still
    resolves every one of them back to this SAME leg by filename.
    """
    if len(leg_latlon) < 2:
        raise ValueError("leg_latlon needs at least 2 points")

    walker_color = walker_color or [30, 136, 255]
    upcoming_color = upcoming_color or [170, 170, 170, 200]
    hud_labels = video_text.current_labels()
    mode_hud = _localized_hud(_MODE_HUD.get(mode, _DEFAULT_MODE_HUD), hud_labels)
    if travel_speed_kmh is None:
        travel_speed_kmh = mode_hud["default_speed_kmh"]

    heights = usable_heights(leg_elevations, len(leg_latlon))  # [NOTE] [Heatmap] same points as leg_latlon, before de-duplication
    df_raw = pd.DataFrame([{"lat": lat, "lon": lon} for lat, lon in leg_latlon])
    if heights is not None:
        df_raw["ele"] = heights
    df_raw = df_raw.drop_duplicates(subset=["lat", "lon"]).reset_index(drop=True)
    if len(df_raw) < 2:
        raise ValueError("leg_latlon collapsed to <2 distinct points after de-duplication")

    leg_dist_km = cumulative_distance_km(df_raw["lon"].tolist(), df_raw["lat"].tolist())
    total_leg_km = leg_dist_km[-1]

    segment_plan = _segment_plan(df_raw, leg_dist_km, landmarks, target_duration_seconds)
    leg_duration = (
        max(1.0, float(target_duration_seconds)) if target_duration_seconds is not None
        else max(3.0, (total_leg_km / travel_speed_kmh) * 3600.0)
    )
    wait_spots, stands = [], []
    starts = piece_start_cues or start_cue_seconds
    if target_duration_seconds is not None:
        waited_plan, wait_spots, held = _wait_view_plan(df_raw, leg_dist_km, segment_plan or [(len(df_raw) - 1, leg_duration)], landmarks, starts)
        if wait_spots:
            segment_plan, leg_duration = waited_plan, leg_duration - held
            if pace_cues:
                logger.info("Leg %s has {view wait}: its {slow}/{fast}/{stop} cues are not used.", dest_label)
        elif pace_cues and pace_cues.get("spans"):
            segment_plan, stands, held = _paced_plan(
                leg_dist_km, segment_plan or [(len(df_raw) - 1, leg_duration)], pace_cues["spans"], starts,
                pace_cues.get("slow", tuning.PACE_SLOW_FACTOR), pace_cues.get("fast", tuning.PACE_FAST_FACTOR),
            )
            leg_duration -= held
        if at_cues:  # {at N}: composes with either branch above, or neither
            segment_plan = _at_points_plan(
                df_raw, leg_dist_km, segment_plan or [(len(df_raw) - 1, leg_duration)], at_cues, starts, stands,
            )
    total_frames = max(10, int(leg_duration * fps))

    smooth_df = interpolate_route_data(
        df_raw, leg_duration, total_frames, total_leg_km, leg_dist_km, segment_plan=segment_plan,
        arrival_slow_seconds=arrival_slow_seconds,
    )
    smooth_df = _insert_stands(smooth_df, stands, fps)

    step_km = [0.0] + [
        haversine_km(
            smooth_df.iloc[i]["lon"], smooth_df.iloc[i]["lat"],
            smooth_df.iloc[i + 1]["lon"], smooth_df.iloc[i + 1]["lat"],
        )
        for i in range(len(smooth_df) - 1)
    ]
    cum_km = pd.Series(step_km).cumsum()
    remaining_km = cum_km.iloc[-1] - cum_km

    route_preview_path = df_raw[["lon", "lat"]].values.tolist()
    segment_colors = (
        quantize(leg_segment_colors(df_raw[["lat", "lon"]].values.tolist(), df_raw["ele"].tolist()) or [])
        if "ele" in df_raw.columns else []
    ) or None
    # The whole-leg "locked" camera: fits the leg's entire path in frame
    # (not a close street-level follow) and, once the intro's zoom-in
    # finishes, stays fixed there for the rest of the leg's walking
    # animation -- see _record_leg's main loop, which no longer re-centers
    # on the walker every frame the way the old chase-cam did. Capped at
    # follow_zoom so a very short/tight leg's fit-zoom can't exceed the
    # level the rest of this module treats as "close" street level.
    # The whole-leg "locked" camera: fits the leg's entire path in frame.
    # SPECIAL CASE: if the leg is interrupted by a connected stop-by photo pause,
    # compute the bounding box only up to that first stop-by so the camera
    # tightly frames the segment actually being walked in this clip, instead
    # of zooming out to fit the entire multi-segment route at once.
    fit_end = len(df_raw)
    for lm in (landmarks or []):
        if lm.get("pops_after") is not None:
            continue  # popped up at a stop, not walked to: the frame still shows the walk ahead
        if lm.get("connect_to_route") and lm.get("popup_image") and lm.get("lat") is not None and lm.get("lon") is not None:
            sq_dist = (df_raw["lat"] - lm["lat"]) ** 2 + (df_raw["lon"] - lm["lon"]) ** 2
            closest_idx = int(sq_dist.idxmin())
            # Use only a minimal +2 buffer. The previous +10 included points
            # much further down the route, which skewed the bounding box center
            # and pushed the visible portion off-center.
            fit_end = closest_idx + 2
            break

    fit_lons, fit_lats = _framed_points(df_raw, 0, fit_end, landmarks)
    fit_span_km = haversine_km(min(fit_lons), min(fit_lats), max(fit_lons), max(fit_lats))
    leg_padding = tuning.LEG_FRAME_PADDING_MAX_SPAN
    for max_span, padding in tuning.LEG_FRAME_PADDING_BY_SPAN_KM:
        if fit_span_km <= max_span:
            leg_padding = padding
            break
    top_px, bottom_px = _leg_bands(themed, output_size, bottom_reserve_px)
    locked_lon, locked_lat, locked_zoom = _fit_view_for_path(
        fit_lons, fit_lats, output_size,
        padding_frac=leg_padding, pitch=follow_pitch,
        bottom_margin_px=bottom_px,
        top_margin_px=top_px,
    )
    # Capped so a very short leg doesn't zoom to an abstract block-level crop.
    locked_zoom = min(locked_zoom, tuning.LEG_FRAME_MAX_ZOOM)
    if prior_trail and opening_view:
        # The walk goes on from the leg before: keep its zoom where that still suits this leg, so the camera only slides.
        locked_zoom = _joined_zoom(locked_zoom, float(opening_view["zoom"]))
    # A frame of the walk up to a stop-by, or one keeping the last leg's zoom, can press the destination's pin
    # against the edge.
    locked_lon, locked_lat, locked_zoom = _view_keeping_pin(
        (locked_lon, locked_lat, locked_zoom), fit_lons, fit_lats,
        (df_raw["lon"].iloc[-1], df_raw["lat"].iloc[-1]), output_size, pitch=follow_pitch,
        padding_frac=leg_padding, bottom_margin_px=bottom_px, top_margin_px=top_px,
    )

    # The real map scale in this framing (deck.gl: 512 px tiles), so name tags are placed off the line as drawn.
    label_mpp = 40075016.686 * math.cos(math.radians(locked_lat)) / (512 * 2 ** locked_zoom)
    label_avoid = list(zip(df_raw["lat"], df_raw["lon"])) + [(p[0], p[1]) for p in prior_trail or []]

    # This leg's own grey guide line -- from this leg's start waypoint to
    # its destination only. Neighboring legs' routes are deliberately never
    # drawn here (they used to be, as static blue/green "context" lines,
    # but on an out-and-back route they frequently retrace the same street
    # as this leg and just painted over/confused this leg's own guide line
    # with an irrelevant one) -- each leg's clip shows only its own path.
    base_layers = [
        # A sub course leg: the main course [lon, lat] faint underneath, for where it branches off.
        *([pdk.Layer(
            "GeoJsonLayer", id="main-course",
            data=_route_linestring_feature(context_path, line_color=list(tuning.SUB_COURSE_MAIN_LINE_COLOR)),
            stroked=True, filled=False, get_line_color="properties.line_color",
            line_width_scale=1, line_width_min_pixels=max(2, line_thickness // 2),
        )] if context_path and len(context_path) > 1 else []),
        pdk.Layer(
            "GeoJsonLayer", id="route-preview",
            data=(
                _route_gradient_feature(route_preview_path, [c[:3] + [upcoming_color[3] if len(upcoming_color) > 3 else 200] for c in segment_colors])
                if segment_colors else _route_linestring_feature(route_preview_path, line_color=upcoming_color)
            ),
            stroked=True, filled=False, get_line_color="properties.line_color",
            # Exactly the walked trail's own thickness (see _record_leg's
            # 'walker-trail' layer) -- the guide line is the SAME road, just
            # not yet travelled, so a thinner stroke made the trail look like
            # it was widening as it advanced rather than filling the line in.
            line_width_scale=1, line_width_min_pixels=line_thickness,
        ),
    ]
    if prior_line and prior_trail and len(prior_trail) >= 2:
        # The leg walked just before: the walk carries on from it, and it fades away while the camera moves into
        # this leg (_prior_trail_opacity).
        base_layers.insert(0, pdk.Layer(
            "GeoJsonLayer", id="prior-trail",
            data=_route_linestring_feature([[p[1], p[0]] for p in prior_trail], line_color=walker_color),
            stroked=True, filled=False, get_line_color="properties.line_color",
            line_width_scale=1, line_width_min_pixels=line_thickness,
        ))
    route_pts = label_avoid  # place-name pills sit where they hide the least of it
    # One space for every pill on this leg, so a name lands on neither another name nor a marker. The markers go
    # in first (the pins below are added to the deck later, but the pills are placed against all of them).
    label_space = LabelSpace(locked_lat, locked_lon, label_mpp) if label_mpp else None
    if label_space:
        pin_w = 60 * _TEARDROP_PIN_W / _TEARDROP_PIN_H
        label_space.pin(df_raw.iloc[0]["lat"], df_raw.iloc[0]["lon"], pin_w, 60, anchor_bottom=True)
        if dest_pin is not False:
            label_space.pin(df_raw.iloc[-1]["lat"], df_raw.iloc[-1]["lon"], pin_w, 60, anchor_bottom=True)
        for lm in landmarks or []:
            label_space.pin(lm["lat"], lm["lon"], 14, 14)  # the landmark dot (radius 7, centred on the point)
        # The HUD's own corners, in the same centre-relative px: the top pill row, the compass under it and the
        # summary card. A name placed there was hidden behind (or peeked out between) the HUD pills.
        hw, hh = output_size[0] / 2, output_size[1] / 2
        corners = ((-hw, -hh, hw, -hh + 100), (hw - 140, -hh, hw, -hh + 270), (hw - 760, hh - 200, hw, hh))
        if themed:
            corners = [(x0 - hw, y0 - hh, x1 - hw, y1 - hh) for x0, y0, x1, y1 in themed.room(output_size)]
        for box in corners:
            label_space.add(box)
        # Slabs just outside the frame: a spot that leaves it counts as taken, so a pill beside an edge stop moves
        # to another side (it still wins if every spot is out, rather than vanishing).
        big = 4000
        for box in ((-hw - big, -hh - big, -hw, hh + big), (hw, -hh - big, hw + big, hh + big),
                    (-hw - big, -hh - big, hw + big, -hh), (-hw - big, hh, hw + big, hh + big)):
            label_space.add(box, gap=0)
    base_layers.extend(_landmark_layers(landmarks or [], id_prefix="leg-landmark", white_dot=True, avoid=route_pts,
                                        mpp=label_mpp, space=label_space))
    # The start pin is static (this leg's starting point never moves) so it
    # goes straight into base_layers and is visible for the whole clip, same
    # as the destination pin below.
    start_lat, start_lon = df_raw.iloc[0]["lat"], df_raw.iloc[0]["lon"]
    if prior_trail and prior_pin:  # the leg before's start pin, fading with its line; under this leg's own pins
        base_layers.append(
            pdk.Layer(
                "IconLayer", id="prior-trail-pin",
                data=[{
                    "lon": prior_trail[0][1], "lat": prior_trail[0][0],
                    "icon": {
                        "url": _leg_pin_url(prior_pin, _START_PIN_URL), "width": _TEARDROP_PIN_W,
                        "height": _TEARDROP_PIN_H, "anchorY": _TEARDROP_PIN_H,
                    },
                }],
                get_icon="icon", get_position="[lon, lat]",
                get_size=60, size_units="'pixels'", size_scale=1, pickable=False,
            )
        )
    base_layers.append(
        pdk.Layer(
            "IconLayer", id="leg-start-pin",
            data=[{
                "lon": start_lon, "lat": start_lat,
                "icon": {
                    "url": _leg_pin_url(start_pin, _START_PIN_URL), "width": _TEARDROP_PIN_W,
                    "height": _TEARDROP_PIN_H, "anchorY": _TEARDROP_PIN_H,
                },
            }],
            get_icon="icon", get_position="[lon, lat]",
            get_size=60, size_units="'pixels'", size_scale=1, pickable=False,
        )
    )
    # The departure's own place name, in the same pill every other label
    # uses. route_chain is this leg's places in travel order, so its FIRST
    # entry is the waypoint this pin marks (the chain is omitted on a leg
    # that has no names at all, in which case the pin just goes unlabelled).
    start_label = (route_chain[0] if route_chain else "") or ""
    start_names = _label_pill_layer(
        [{"lon": start_lon, "lat": start_lat, "text": start_label}],
        "leg-start-label",
        size_px=34,
        pixel_offset_y=8, avoid=route_pts, clear_above=64, clear_side=26, mpp=label_mpp, space=label_space,
    )
    base_layers.extend(start_names)
    # Destination pin + name pill, shown for the whole leg (stop-by-cut
    # pieces included) so the viewer sees where the route is headed.
    dest_lat, dest_lon = df_raw.iloc[-1]["lat"], df_raw.iloc[-1]["lon"]
    if dest_pin is not False:  # False = a return stop: name pill only
        base_layers.append(
            pdk.Layer(
                "IconLayer", id="leg-dest-pin",
                data=[{
                    "lon": dest_lon, "lat": dest_lat,
                    "icon": {
                        "url": _leg_pin_url(dest_pin, _DEST_PIN_URL), "width": _TEARDROP_PIN_W,
                        "height": _TEARDROP_PIN_H, "anchorY": _TEARDROP_PIN_H,
                    },
                }],
                get_icon="icon", get_position="[lon, lat]",
                get_size=60, size_units="'pixels'", size_scale=1, pickable=False,
            )
        )
    dest_names = _label_pill_layer(
        [{"lon": dest_lon, "lat": dest_lat, "text": dest_label or ""}],
        "leg-dest-label",
        size_px=34,
        pixel_offset_y=8, avoid=route_pts, clear_above=64, clear_side=26, mpp=label_mpp, space=label_space,
    )
    base_layers.extend(dest_names)
    if prior_trail and prior_label:  # placed last, so it never moves this leg's own names
        base_layers.extend(
            _label_pill_layer(
                [{"lon": prior_trail[0][1], "lat": prior_trail[0][0], "text": prior_label}],
                "prior-trail-label",
                size_px=34,
                pixel_offset_y=8, avoid=route_pts, clear_above=64, clear_side=26, mpp=label_mpp, space=label_space,
            )
        )


    view_state = pdk.ViewState(
        longitude=locked_lon, latitude=locked_lat,
        zoom=locked_zoom, pitch=follow_pitch, bearing=0,
    )
    deck = pdk.Deck(
        layers=base_layers, initial_view_state=view_state,
        map_provider="mapbox", map_style=map_style,
        api_keys={"mapbox": mapbox_key or MAPBOX_API_KEY},
        views=[pdk.View(type="MapView", controller=False)],
    )

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="navivi_pydeck_residential_") as html_dir:
        html_path = os.path.join(html_dir, "leg.html")
        deck.to_html(html_path)
        patch_pydeck_html(html_path)

        # The merged top bar's progress segment: "Stop N of total". None (no segment at all) when either end
        # is unknown.
        current_stop = stop_number or _pin_stop_number(dest_pin, total_stops)
        progress = (current_stop, total_stops) if current_stop and total_stops else None
        # The chain pill's own start/end circle badges -- the same S/E/number glyph already on that
        # waypoint's map pin (pin_icons' numbered teardrop), not a fresh number of our own.
        chain_badges = (
            (start_pin or {}).get("glyph"),
            (dest_pin or {}).get("glyph") if dest_pin is not False else None,
        )

        produced_paths = asyncio.run(_record_leg(
            html_path, html_dir, output_size, output_path, fps,
            df_raw, smooth_df, remaining_km, total_frames, dest_label,
            travel_speed_kmh, arrive_threshold_m, line_thickness, walker_color,
            follow_zoom, follow_pitch, mode_hud, arrival_hold_seconds, route_chain,
            topdown_transition_seconds, topdown_zoom_delta, dest_lat, dest_lon,
            total_leg_km, leg_dist_km, locked_lon, locked_lat, locked_zoom,
            dest_popup_image, dest_popup_freeze_seconds, landmarks,
            start_popup_image, start_popup_freeze_seconds, start_cue_seconds,
            arrival_photo_hold_seconds, arrival_wait_seconds, dest_image_display,
            hud_card_png=hud_card_png, theme=theme, bottom_reserve_px=bottom_reserve_px,
            segment_colors=segment_colors, opening_photo=opening_photo,
            opening_view=opening_view, end_view_path=end_view_path, wait_spots=wait_spots, prior_trail=prior_trail,
            hold_end_card=hold_end_card, progress=progress, chain_badges=chain_badges, stopby_chain=stopby_chain,
            piece_start_cues=piece_start_cues, dest_popup_narration_seconds=dest_popup_narration_seconds,
            themed=themed, ripple_dest=ripple_dest,
            name_pills=(start_names[0].data[0], dest_names[0].data[0]) if start_names and dest_names else None,
        ))

    logger.info(f"Residential leg rendered ({mode}): {produced_paths}")
    return produced_paths


async def _record_leg(
    html_path, html_dir, output_size, output_path, fps,
    df_raw, smooth_df, remaining_km, total_frames, dest_label,
    travel_speed_kmh, arrive_threshold_m, line_thickness, walker_color,
    follow_zoom, follow_pitch, mode_hud, arrival_hold_seconds=2.0, route_chain=None,
    topdown_transition_seconds=tuning.LEG_ZOOM_SECONDS, topdown_zoom_delta=6.0, dest_lat=None, dest_lon=None,
    total_leg_km=None, leg_dist_km=None,
    locked_lon=None, locked_lat=None, locked_zoom=None,
    dest_popup_image=None, dest_popup_freeze_seconds=None, landmarks=None,
    start_popup_image=None, start_popup_freeze_seconds=None, start_cue_seconds=None,
    arrival_photo_hold_seconds=None, arrival_wait_seconds=None, dest_image_display="cover",
    hud_card_png: Optional[Callable[[float, float, bool, float], bytes]] = None,
    theme: Optional[str] = None,
    bottom_reserve_px: float = 0.0,
    segment_colors: Optional[List[List[int]]] = None,
    opening_photo: bool = True,
    opening_view: Optional[Dict] = None,
    prior_trail: Optional[List[List[float]]] = None,
    end_view_path: Optional[str] = None,
    wait_spots: Optional[List] = None,
    hold_end_card: bool = False,
    progress: Optional[Tuple[int, int]] = None,
    chain_badges: Optional[Tuple[Optional[str], Optional[str]]] = None,
    stopby_chain: Optional[List[List[Any]]] = None,
    piece_start_cues: Optional[List[Optional[float]]] = None,
    dest_popup_narration_seconds: Optional[float] = None,
    themed: Optional[ThemedLegHud] = None,
    ripple_dest: bool = False,
    name_pills: Optional[Tuple[Dict, Dict]] = None,
):
    """`wait_spots`: [(walk seconds, card, hold seconds)] for {view wait} street views (see _wait_view_plan).
    `hold_end_card`: the arrival photo card (pip) stays up at the end instead of fading: the next leg slides on with it
    (its box goes into the end view file, `opening_view["card"]` of that leg)."""
    from playwright.async_api import async_playwright
    wait_spots = wait_spots or []

    hud_labels = video_text.current_labels()
    hud_minutes = hud_labels["hud_minutes"]

    # A leg normally writes into ONE output file; a stop-by's photo pause can cut it into more (frame_sink.py).
    sink = await FrameSink.open(output_path, fps)
    proc_ref, produced_paths, frame_state = sink.proc_ref, sink.produced_paths, sink.frame_state
    _finalize_clip, _cut_to_new_clip = sink.finalize, sink.cut
    rings: List[Ring] = []

    async def _write_frame(frame: bytes):
        await sink.write(ripple_frame(frame, rings, frame_state["count"], fps))
        frame_state["last"] = frame  # a held frame is repeated without its rings baked in

    def _ring(lon, lat, closed: bool = False, view=None) -> None:
        """Rings go out from this place, starting on the next frame."""
        x, y = _project_lonlat_to_px(
            lon, lat, *(view or (locked_lon, locked_lat, locked_zoom)), output_size, pitch=follow_pitch)
        rings.append((frame_state["count"], x, y, tuning.CLOSED_PIN_COLOR if closed else (51, 51, 51)))

    end_card: Dict[str, Any] = {}  # the card left up at the end (hold_end_card)

    async def _play_leg_photo_card(
        image_path, freeze_seconds_raw, card_key: str, marker_px=None, grow: bool = False,
        cut_after: bool = False, hold_seconds: Optional[float] = None,
        quick: bool = False, small_hold_seconds: Optional[float] = None,
        pip_end: bool = False, view=None, prefer_top: bool = False,
    ) -> bool:
        """Shared by every one of this leg's photo beats -- the opening
        departure preview (`start_popup_image`, only ever set on the trip's
        very first leg), the opening destination preview
        (`dest_popup_image`), and the at-arrival destination preview (see
        this function's own arrival caller) -- called one after another
        (never concurrently) on this leg's single page/DOM, so all three
        safely reuse the same element ids; `card_key` only needs to keep
        their COPIED IMAGE FILEs distinct (see pedestrian.py's own stop-by
        trigger_index comment on why a shared filename risks serving the
        wrong cached photo).

        `marker_px`: where the card's leader line points -- defaults to the
        viewport's own center (correct for the two OPENING previews, whose
        camera is centered exactly on the start marker for that whole warm
        phase -- see the warm_js call). The at-arrival call passes the
        destination pin's own actual on-screen position instead (projected
        via `_project_lonlat_to_px`), since the locked camera does NOT
        recenter on it.

        `grow` (default False): fullscreen photo -> shrink to a small
        leader-line card -> freeze -> fade out -- used for the two OPENING
        previews. True reverses the direction -- pops in AT the small card
        size (leader line already drawn) -> holds -> GROWS to fullscreen ->
        freeze -> fade out -- mirroring `_play_stopby_photo_pause`'s own
        card-then-fullscreen treatment, so the at-arrival preview reads
        consistently with every other in-route popup instead of standing
        out as the only fullscreen-first one.

        `cut_after` (grow only): skips the fade-out -- holds at fullscreen
        for `freeze_sec` then returns immediately, leaving the fullscreen
        photo as the last frame written. The caller is expected to end the
        clip right there (no outro afterward) rather than write anything
        more after this returns.

        `hold_seconds`: overrides how long the photo is held at its final
        size, replacing both the waypoint's own `freeze_seconds_raw` AND the
        POPUP_MIN_DISPLAY_SECONDS floor it would otherwise be clamped to --
        the at-arrival caller uses it for a hold deliberately shorter than
        that floor.

        Returns True if it actually played something (a caller that also
        wants to skip its own post-photo steps, like the outro, checks
        this instead of re-deriving "did this leg have a photo" itself)."""
        if not image_path or not os.path.exists(image_path):
            return False
        img_ext = os.path.splitext(image_path)[1] or ".jpg"
        img_name = f"leg_photo_card_{card_key}{img_ext}"
        shutil.copy2(image_path, os.path.join(html_dir, img_name))
        img_url = f"http://127.0.0.1:{port}/{img_name}"

        # quick (the at-arrival photo): a brief pop-in and an immediate grow
        # to fullscreen - a transition, not a beat to sit on.
        fade_in_s, small_hold_s, grow_s = (0.2, 0.0, tuning.FULLSCREEN_GROW_SECONDS) if quick else (0.3, 0.4, tuning.FULLSCREEN_GROW_SECONDS)
        if small_hold_seconds is not None:
            small_hold_s = float(small_hold_seconds)  # arrived early: the small card waits for the voice
        if hold_seconds is not None:
            # Explicit override -- NOT run through the POPUP_MIN_DISPLAY_
            # SECONDS floor below, since the only caller that passes it
            # deliberately wants a hold shorter than that floor (see
            # tuning.RESIDENTIAL_ARRIVAL_POPUP_HOLD_SECONDS).
            freeze_sec = float(hold_seconds)
        else:
            freeze_sec = (
                float(freeze_seconds_raw)
                if freeze_seconds_raw is not None
                else tuning.POPUP_MIN_DISPLAY_SECONDS
            )
            freeze_sec = min(
                max(freeze_sec, tuning.POPUP_MIN_DISPLAY_SECONDS),
                tuning.POPUP_FREEZE_SECONDS_MAX,
            )

        out_w, out_h = output_size

        card_w = 360.0
        # Same aspect ratio as the fullscreen frame itself (not the photo's
        # own natural aspect ratio) -- with object-fit:cover, changing the
        # BOX's aspect ratio mid-shrink/grow changes which slice of the
        # photo is visible, so the image read as swapping to a different
        # crop/zoom partway through. Keeping the box's aspect ratio
        # constant throughout means the same crop is shown at every size,
        # just scaled.
        card_h = card_w * (float(out_h) / float(out_w))
        full_box = (0.0, 0.0, float(out_w), float(out_h))
        if marker_px is None:
            # The camera is centered exactly on the start marker for this
            # whole phase (see warm_js in the caller), so its on-screen
            # position is simply the viewport's own center -- no need to
            # reproject lon/lat to pixels.
            marker_px = (out_w / 2.0, out_h / 2.0)

        # Place the popup image floating directly above the marker, instead
        # of shoving it into a random corner. Target the top of the
        # teardrop pin (which is 44px tall).
        leader_target_y = marker_px[1] - 44.0
        # 108px, not 64: the pin's own name label floats ABOVE the pin (pin_icons.label_offset's own
        # clear_above=64 band) with its own ~34px height on top of that -- 64 only cleared the pin
        # itself, so the card's bottom edge still landed right on the label sitting over it.
        card_gap = 108.0
        card_left = marker_px[0] - card_w / 2.0
        card_top = leader_target_y - card_gap - card_h
        # Clamped to stay fully on screen -- the shrink path's marker_px is
        # always the viewport center so this never kicks in there, but the
        # at-arrival grow path's marker_px is the destination pin's REAL
        # position, which can sit close enough to an edge that the
        # marker-relative placement above would push the card partway off
        # frame. The leader line still points at marker_px itself
        # (unclamped) -- only the card's own box is kept in bounds.
        edge_margin = 20.0
        card_left = min(max(card_left, edge_margin), out_w - card_w - edge_margin)
        card_top = min(max(card_top, edge_margin), out_h - card_h - edge_margin)
        anchor_x = card_left + card_w / 2.0
        anchor_y = card_top + card_h
        if view is not None:
            # `view` (lon, lat, zoom, pitch): the camera this card is shown in; the card goes where it covers
            # the least of the route line (it used to sit straight above the pin, on top of the line).
            route_px = [
                _project_lonlat_to_px(lo, la, view[0], view[1], view[2], output_size, pitch=view[3])
                for lo, la in zip(smooth_df["lon"], smooth_df["lat"])
            ]
            card_left, card_top = _clear_card_spot(
                route_px, marker_px[0], leader_target_y, card_w, card_h, card_gap, edge_margin, out_w, out_h,
                await screen_props(page),  # off the banners, stop chain, compass and summary card too
                prefer_top=prefer_top,
            )
            anchor_x = min(max(marker_px[0], card_left), card_left + card_w)
            anchor_y = min(max(leader_target_y, card_top), card_top + card_h)
        card_box = (card_left, card_top, card_w, card_h)

        # Leader line: a short stub toward the marker rather than a full connector reaching it. The pin
        # and its own name label are deck.gl layers painted on the canvas BELOW this HTML/SVG overlay, so
        # a line drawn all the way to the marker visibly crossed over both of them. Stopping well short
        # reads as the line simply continuing on behind them instead.
        _leader_dx = marker_px[0] - anchor_x
        _leader_dy = leader_target_y - anchor_y
        _leader_dist = math.hypot(_leader_dx, _leader_dy)
        _leader_stub = min(_leader_dist, 40.0)
        if _leader_dist > 1e-6:
            leader_end_x = anchor_x + _leader_dx * (_leader_stub / _leader_dist)
            leader_end_y = anchor_y + _leader_dy * (_leader_stub / _leader_dist)
        else:
            leader_end_x, leader_end_y = anchor_x, anchor_y

        if grow:
            # Pop in AT the small card size with the leader line already
            # drawn (mirrors _play_stopby_photo_pause's own card-then-
            # fullscreen treatment) -- then grows to fullscreen below,
            # instead of opening fullscreen and shrinking down.
            await page.evaluate(
                """([url, left, top, w, h, x1, y1, x2, y2]) => new Promise((resolve) => {
                    const img = document.createElement('img');
                    img.id = 'leg-dest-preview';
                    img.src = url;
                    Object.assign(img.style, {
                        position: 'fixed', zIndex: '9998',
                        left: left + 'px', top: top + 'px', width: w + 'px', height: h + 'px',
                        objectFit: 'cover', opacity: '0', borderRadius: '15px',
                        boxShadow: '0 15px 35px rgba(0,0,0,0.4)',
                    });
                    document.body.appendChild(img);

                    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
                    svg.id = 'leg-dest-leader';
                    Object.assign(svg.style, {
                        position: 'fixed', inset: '0', width: '100vw', height: '100vh',
                        zIndex: '9997', pointerEvents: 'none',
                    });
                    const line = document.createElementNS(svg.namespaceURI, 'line');
                    line.id = 'leg-dest-leader-line';
                    line.setAttribute('x1', x1); line.setAttribute('y1', y1);
                    line.setAttribute('x2', x2); line.setAttribute('y2', y2);
                    line.setAttribute('stroke', 'white');
                    line.setAttribute('stroke-width', '3');
                    line.setAttribute('opacity', '0');
                    svg.appendChild(line);
                    document.body.appendChild(svg);

                    if (img.decode) { img.decode().then(resolve).catch(resolve); }
                    else { img.onload = resolve; img.onerror = resolve; }
                    setTimeout(resolve, 2000);
                })""",
                [
                    img_url, card_box[0], card_box[1], card_box[2], card_box[3],
                    anchor_x, anchor_y, leader_end_x, leader_end_y,
                ],
            )
            await _wait_for_paint(page)

            fade_in_frames = max(1, int(fade_in_s * fps))
            for i in range(fade_in_frames):
                alpha = (i + 1) / fade_in_frames
                await page.evaluate(
                    """(alpha) => {
                        const img = document.getElementById('leg-dest-preview');
                        if (img) img.style.opacity = alpha;
                        const line = document.getElementById('leg-dest-leader-line');
                        if (line) line.setAttribute('opacity', alpha);
                    }""",
                    alpha,
                )
                await _write_frame(await page.screenshot(**_FRAME_SHOT))

            hold_small_png = await page.screenshot(**_FRAME_SHOT)
            if pip_end:
                # image_display "pip": the photo stays a small card - it never
                # grows. It holds (at least a beat, longer if the walker is
                # waiting for the voice), then fades: the clip ends on the plain
                # map, the frame the next leg opens on (`opening_view`).
                for _ in range(max(1, int(max(0.5, small_hold_s) * fps))):
                    await _write_frame(hold_small_png)
                if hold_end_card:
                    end_card.update(image=image_path, box=list(card_box), anchor=[anchor_x, anchor_y],
                                    marker=[leader_end_x, leader_end_y])
                    return True
                fade_frames = max(1, int(tuning.LEG_PHOTO_FADE_SECONDS * fps))
                for i in range(fade_frames):
                    await page.evaluate(
                        """(alpha) => {
                            const img = document.getElementById('leg-dest-preview');
                            if (img) img.style.opacity = alpha;
                            const line = document.getElementById('leg-dest-leader-line');
                            if (line) line.setAttribute('opacity', alpha);
                        }""",
                        1.0 - (i + 1) / fade_frames,
                    )
                    await _write_frame(await page.screenshot(**_FRAME_SHOT))
                return True
            for _ in range(int(small_hold_s * fps) if quick else max(1, int(small_hold_s * fps))):
                await _write_frame(hold_small_png)

            grow_frames = max(1, int(grow_s * fps))
            for i in range(grow_frames):
                t = _ease_in_out_cubic((i + 1) / grow_frames)
                left = card_box[0] + (full_box[0] - card_box[0]) * t
                top = card_box[1] + (full_box[1] - card_box[1]) * t
                w = card_box[2] + (full_box[2] - card_box[2]) * t
                h = card_box[3] + (full_box[3] - card_box[3]) * t
                radius = 15.0 * (1.0 - t)
                # Leader line fades out over the first ~2/3 of the grow so
                # it's gone well before the card fills the frame (a line
                # still pointing at a full-bleed image reads as a stray
                # mark, not a callout).
                line_alpha = max(0.0, 1.0 - t * 1.5)
                await page.evaluate(
                    """([left, top, w, h, radius, alpha]) => {
                        const img = document.getElementById('leg-dest-preview');
                        if (img) {
                            img.style.left = left + 'px';
                            img.style.top = top + 'px';
                            img.style.width = w + 'px';
                            img.style.height = h + 'px';
                            img.style.borderRadius = radius + 'px';
                        }
                        const line = document.getElementById('leg-dest-leader-line');
                        if (line) line.setAttribute('opacity', alpha);
                    }""",
                    [left, top, w, h, radius, line_alpha],
                )
                await _write_frame(await page.screenshot(**_FRAME_SHOT))

            full_hold_png = await page.screenshot(**_FRAME_SHOT)
            for _ in range(max(1, int(freeze_sec * fps))):
                await _write_frame(full_hold_png)

            if cut_after:
                # No fade-out, no cleanup evaluate -- the fullscreen photo
                # is meant to be the LAST frame this clip ever writes; the
                # caller ends the clip right after this returns instead of
                # continuing on to an outro.
                return True

            fade_frames = max(1, int(tuning.LEG_PHOTO_FADE_SECONDS * fps))
            for i in range(fade_frames):
                alpha = 1.0 - ((i + 1) / fade_frames)
                await page.evaluate(
                    """(alpha) => {
                        const img = document.getElementById('leg-dest-preview');
                        if (img) img.style.opacity = alpha;
                    }""",
                    alpha,
                )
                await _write_frame(await page.screenshot(**_FRAME_SHOT))

            await page.evaluate(
                """() => {
                    const img = document.getElementById('leg-dest-preview');
                    if (img) img.remove();
                    const svg = document.getElementById('leg-dest-leader');
                    if (svg) svg.remove();
                }"""
            )
            return True

        await page.evaluate(
            """([url, w, h]) => new Promise((resolve) => {
                const img = document.createElement('img');
                img.id = 'leg-dest-preview';
                img.src = url;
                Object.assign(img.style, {
                    position: 'fixed', zIndex: '9998',
                    left: '0px', top: '0px', width: w + 'px', height: h + 'px',
                    objectFit: 'cover', opacity: '1',
                    boxShadow: '0 15px 35px rgba(0,0,0,0.4)',
                });
                document.body.appendChild(img);
                if (img.decode) { img.decode().then(resolve).catch(resolve); }
                else { img.onload = resolve; img.onerror = resolve; }
                setTimeout(resolve, 2000);
            })""",
            [img_url, out_w, out_h],
        )
        await _wait_for_paint(page)

        hold_full_png = await page.screenshot(**_FRAME_SHOT)
        for _ in range(max(1, int(0.4 * fps))):
            await _write_frame(hold_full_png)

        # Leader line: a thin callout from the card's near (bottom-left)
        # corner down to the start marker, with a small dot at the marker
        # end -- an SVG overlay rather than a deck.gl layer since it needs
        # to track the CARD's own screen-space animation, not a map
        # coordinate. Added once here, then just updated in place through
        # the shrink/freeze/fade phases below.
        await page.evaluate(
            """([x2, y2]) => {
                const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
                svg.id = 'leg-dest-leader';
                Object.assign(svg.style, {
                    position: 'fixed', inset: '0', width: '100vw', height: '100vh',
                    zIndex: '9997', pointerEvents: 'none',
                });
                const line = document.createElementNS(svg.namespaceURI, 'line');
                line.id = 'leg-dest-leader-line';
                line.setAttribute('stroke', 'white');
                line.setAttribute('stroke-width', '3');
                line.setAttribute('opacity', '0');
                svg.appendChild(line);
                document.body.appendChild(svg);
            }""",
            [marker_px[0], leader_target_y],
        )

        shrink_frames = max(1, int(tuning.FULLSCREEN_SHRINK_SECONDS * fps))
        for i in range(shrink_frames):
            t = _ease_in_out_cubic((i + 1) / shrink_frames)
            left = full_box[0] + (card_box[0] - full_box[0]) * t
            top = full_box[1] + (card_box[1] - full_box[1]) * t
            w = full_box[2] + (card_box[2] - full_box[2]) * t
            h = full_box[3] + (card_box[3] - full_box[3]) * t
            radius = 15.0 * t
            leader_x1 = left + w / 2.0
            leader_y1 = top + h
            await page.evaluate(
                """([left, top, w, h, radius, x1, y1]) => {
                    const img = document.getElementById('leg-dest-preview');
                    if (img) {
                        img.style.left = left + 'px';
                        img.style.top = top + 'px';
                        img.style.width = w + 'px';
                        img.style.height = h + 'px';
                        img.style.borderRadius = radius + 'px';
                    }
                    const line = document.getElementById('leg-dest-leader-line');
                    if (line) {
                        line.setAttribute('x1', x1);
                        line.setAttribute('y1', y1);
                        line.setAttribute('x2', x1);
                        line.setAttribute('y2', y1);
                        line.setAttribute('opacity', '0');
                    }
                }""",
                [left, top, w, h, radius, leader_x1, leader_y1],
            )
            png_bytes = await page.screenshot(**_FRAME_SHOT)
            await _write_frame(png_bytes)

        # The line only draws in once the card has settled at its final
        # small size -- growing it DURING the shrink (card corner still
        # moving fast) read as a flickery diagonal streak, not a deliberate
        # callout.
        leader_grow_frames = max(1, int(0.3 * fps))
        anchor_x = card_box[0] + card_w / 2.0
        anchor_y = card_box[1] + card_h
        # Same short-stub logic as the other leader line above (card settled at its final small size
        # here, so recomputed against THIS anchor): stop well short of the marker/label instead of
        # drawing across them.
        _leader_dx = marker_px[0] - anchor_x
        _leader_dy = leader_target_y - anchor_y
        _leader_dist = math.hypot(_leader_dx, _leader_dy)
        _leader_stub = min(_leader_dist, 40.0)
        if _leader_dist > 1e-6:
            leader_end_x = anchor_x + _leader_dx * (_leader_stub / _leader_dist)
            leader_end_y = anchor_y + _leader_dy * (_leader_stub / _leader_dist)
        else:
            leader_end_x, leader_end_y = anchor_x, anchor_y
        for i in range(leader_grow_frames):
            t = _ease_in_out_cubic((i + 1) / leader_grow_frames)
            await page.evaluate(
                """([x2, y2, alpha]) => {
                    const line = document.getElementById('leg-dest-leader-line');
                    if (line) {
                        line.setAttribute('x2', x2);
                        line.setAttribute('y2', y2);
                        line.setAttribute('opacity', alpha);
                    }
                }""",
                [
                    anchor_x + (leader_end_x - anchor_x) * t,
                    anchor_y + (leader_end_y - anchor_y) * t,
                    t,
                ],
            )
            png_bytes = await page.screenshot(**_FRAME_SHOT)
            await _write_frame(png_bytes)

        freeze_png = await page.screenshot(**_FRAME_SHOT)
        for _ in range(max(1, int(freeze_sec * fps))):
            await _write_frame(freeze_png)

        fade_frames = max(1, int(tuning.LEG_PHOTO_FADE_SECONDS * fps))
        for i in range(fade_frames):
            alpha = 1.0 - ((i + 1) / fade_frames)
            await page.evaluate(
                """([alphaVal]) => {
                    const img = document.getElementById('leg-dest-preview');
                    if (img) img.style.opacity = alphaVal;
                    const svg = document.getElementById('leg-dest-leader');
                    if (svg) svg.style.opacity = alphaVal;
                }""",
                [alpha],
            )
            png_bytes = await page.screenshot(**_FRAME_SHOT)
            await _write_frame(png_bytes)

        await page.evaluate(
            """() => {
                const img = document.getElementById('leg-dest-preview');
                if (img) img.remove();
                const svg = document.getElementById('leg-dest-leader');
                if (svg) svg.remove();
            }"""
        )
        return True

    server, port = start_local_server(html_dir)
    try:
        rel_path = os.path.relpath(html_path, html_dir).replace("\\", "/")
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            try:
                context = await browser.new_context(viewport={"width": output_size[0], "height": output_size[1]})
                page = await context.new_page()
                page.on("pageerror", lambda exc: logger.error(f"  [PAGE ERROR] {exc}"))
                await page.goto(f"http://127.0.0.1:{port}/{rel_path}")
                try:
                    await page.wait_for_load_state("load", timeout=5000)
                except Exception:
                    pass
                await page.wait_for_timeout(2500)

                # [NOTE] [HUD] One banner: numbered places and the stop-bys between them, in walk order
                # (a stop-by is [name, index of the chain place it comes before, lat, lon]). Items are
                # (text, badge, is_stopby). The banner shows one stretch at a time: from the last stop-by passed
                # (else the start) to the next one (else the end), switched in `_draw_walker_frame`.
                banner_items: List[Tuple[str, Optional[str], bool]] = []
                badges = ([chain_badges[0]] + [None] * (len(route_chain) - 2) + [chain_badges[1]]
                          if route_chain and len(route_chain) >= 2 and chain_badges else [None] * len(route_chain or []))
                for k, place in enumerate(route_chain or []):
                    banner_items += [(s[0], None, True) for s in (stopby_chain or []) if s[1] == k]
                    banner_items.append((place, badges[k], False))
                banner_items += [(s[0], None, True) for s in (stopby_chain or []) if s[1] >= len(route_chain or [])]
                banner_stop_items = [i for i, it in enumerate(banner_items) if it[2]]
                # Without every stop-by's position the stretch can't follow the walker: the whole chain stays up.
                _stopby_frames_ok = all(s[2] is not None and s[3] is not None for s in (stopby_chain or []))

                progress_text = (
                    hud_labels["stop_progress"].format(n=progress[0], total=progress[1]) if progress else None
                )
                await page.evaluate(
                    """async ([css, bannerIcon, timeLabel, cardIcon, chainPlaces, chainBadges, useImgCard, compassSvg, distLabel, progressText, progressN, progressTotal, chainVia, firstStop]) => {
                        const style = document.createElement('style');
                        style.textContent = css;
                        document.head.appendChild(style);

                        const banner = document.createElement('div');
                        banner.id = 'hud-banner';
                        banner.innerHTML = `<span id="hud-banner-text"></span>`;
                        document.body.appendChild(banner);

                        if (progressText) {
                            const stopcount = document.createElement('div');
                            stopcount.id = 'hud-stopcount';
                            const dots = Array.from({ length: progressTotal }, (_, i) =>
                                `<i class="${i < progressN ? 'on' : ''}"></i>`
                            ).join('');
                            stopcount.innerHTML = `<div>${progressText}</div><div class="dots">${dots}</div>`;
                            document.body.appendChild(stopcount);
                        }

                        if (chainPlaces && chainPlaces.length) {
                            const chain = document.createElement('div');
                            chain.id = 'hud-chain';
                            chainPlaces.forEach((p, i) => {
                                if (i > 0) {
                                    const arrow = document.createElement('span');
                                    arrow.className = 'arrow';
                                    arrow.dataset.i = i;
                                    arrow.innerHTML = '<svg viewBox="0 0 24 24" width="1em" height="1em" style="vertical-align:-0.1em"><path d="M5 12h13M13 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
                                    chain.appendChild(arrow);
                                }
                                const badge = chainBadges && chainBadges[i];
                                if (badge) {
                                    const circle = document.createElement('span');
                                    circle.className = 'badge';
                                    circle.textContent = badge;
                                    circle.dataset.i = i;
                                    chain.appendChild(circle);
                                }
                                const place = document.createElement('span');
                                place.className = chainVia && chainVia[i] ? 'place via' : 'place';
                                place.textContent = p;
                                place.dataset.i = i;
                                chain.appendChild(place);
                            });
                            document.body.appendChild(chain);
                            // Shrinks (then ends in "...") to clear whichever pill it would otherwise run into --
                            // the stop-count pill if there is one, else the destination banner -- refitted
                            // before the next paint whenever either one changes size. Measured only after the
                            // webfont is actually loaded: fit-before-ready sized this against the narrower
                            // fallback font, then "Noto Sans JP" swapped in wider and overran the next pill.
                            const neighbor = document.getElementById('hud-stopcount') || banner;
                            const fit = () => {
                                const room = neighbor.getBoundingClientRect().left - 16 - chain.getBoundingClientRect().left;
                                chain.style.fontSize = '';
                                chain.style.maxWidth = '';
                                let size = 30;
                                while (chain.getBoundingClientRect().width > room && size > 16) {
                                    size -= 1;
                                    chain.style.fontSize = size + 'px';
                                }
                                if (chain.getBoundingClientRect().width > room) {
                                    Object.assign(chain.style, { overflow: 'hidden', textOverflow: 'ellipsis', maxWidth: Math.max(room, 0) + 'px' });
                                }
                            };
                            new ResizeObserver(fit).observe(neighbor);
                            // Only items a..b show (the arrow before item a stays hidden), then the font refits.
                            window.__chainWindow = (a, b) => {
                                for (const el of chain.children) {
                                    const i = +el.dataset.i;
                                    el.style.display = i < a || i > b || (i === a && el.className === 'arrow') ? 'none' : '';
                                }
                                fit();
                            };
                            if (document.fonts && document.fonts.ready) { await document.fonts.ready; }
                            if (firstStop >= 0) { window.__chainWindow(0, firstStop); } else { fit(); }
                        }

                        if (compassSvg) {
                            const compassWrap = document.createElement('div');
                            compassWrap.id = 'hud-compass-wrap';
                            compassWrap.insertAdjacentHTML('beforeend', compassSvg);
                            const lbl = document.createElement('div');
                            lbl.id = 'hud-compass-label';
                            compassWrap.appendChild(lbl);
                            document.body.appendChild(compassWrap);
                        }
                        const card = document.createElement('div');
                        card.id = 'hud-card';
                        card.innerHTML = `
                            <div class="metric"><div class="label"><span class="icon">${cardIcon}</span> ${timeLabel}</div><div class="value" id="hud-time">--</div></div>
                            <div class="divider"></div>
                            <div class="metric"><div class="label">${distLabel}</div><div class="value" id="hud-dist">--</div></div>
                        `;
                        document.body.appendChild(card);
                        if (useImgCard) {
                            card.classList.add('hidden');
                            const img = document.createElement('img');
                            img.id = 'hud-card-img';
                            document.body.appendChild(img);
                        }
                    }""",
                    [_hud_css(theme), mode_hud["banner_icon"], mode_hud["time_label"], mode_hud["icon"],
                     [p for p, _, _ in banner_items], [b for _, b, _ in banner_items],
                     hud_card_png is not None,
                     compass_svg(int(tuning.RESIDENTIAL_COMPASS_SIZE_PX))
                     if tuning.RESIDENTIAL_SHOW_COMPASS else "",
                     hud_labels["distance_label"], progress_text,
                     progress[0] if progress else None, progress[1] if progress else None,
                     [v for _, _, v in banner_items],
                     banner_stop_items[0] if banner_stop_items and _stopby_frames_ok else -1],
                )

                hud_card_cache: Dict[Tuple[int, int, bool], str] = {}
                hud_card_shown: List[Optional[str]] = [None]

                # [NOTE] [Heatmap] With the heatmap's heights, an elevation profile sits bottom-left, level with the
                # summary card, and its marker follows the walker.
                elev = None
                if "ele" in df_raw.columns:
                    scale = output_size[1] / 1080.0
                    palette = tuning.ui_theme(theme)
                    label = palette["card_label"]
                    elev = profile_card(
                        df_raw[["lat", "lon"]].values.tolist(), df_raw["ele"].tolist(),
                        (int(tuning.LEG_ELEVATION_CARD_SIZE[0]), int(tuning.LEG_ELEVATION_CARD_SIZE[1])),
                        hud_labels["elevation_profile"],
                        {"text": _css_rgba(palette["card_text"]), "label": _css_rgba(label),
                         "fill": _css_rgba((*label[:3], 40))},
                    )
                    if elev is not None:
                        await page.evaluate(
                            """([svg, bg, left, scale]) => {
                                const card = document.createElement('div');
                                card.id = 'hud-elev-card';
                                card.innerHTML = svg;
                                Object.assign(card.style, {
                                    position: 'fixed', left: left + 'px', bottom: '32px', zIndex: 1000,
                                    background: bg, borderRadius: '24px', boxShadow: '0 6px 20px rgba(0,0,0,0.35)',
                                    fontFamily: '"Noto Sans JP", sans-serif', transformOrigin: 'bottom left',
                                    transform: `scale(${scale})`, lineHeight: 0,
                                });
                                document.body.appendChild(card);
                            }""",
                            [elev[0], _css_rgba(palette["card_bg"]), tuning.LEG_CARD_MARGIN_PX + 20, scale],
                        )

                async def _set_elev(share: float) -> None:
                    """The profile's marker at this share of the leg, the card's bottom level with the summary card's."""
                    if elev is None:
                        return
                    x, y = elev[1](share)
                    await page.evaluate(
                        """([x, y]) => {
                            const marker = document.getElementById('elev-marker');
                            if (marker) marker.setAttribute('transform', `translate(${x},${y})`);
                            const card = document.getElementById('hud-elev-card');
                            const beside = document.getElementById('hud-card-img') || document.getElementById('hud-card');
                            if (card && beside && beside.offsetHeight) {
                                card.style.bottom = (window.innerHeight - beside.getBoundingClientRect().bottom) + 'px';
                            }
                        }""",
                        [x, y],
                    )

                async def _set_hud_card(rem_m: float, rem_min: int, arrived: bool = False) -> None:
                    """Swaps in the summary-card image for these numbers (rendered
                    once per distinct value) and waits for it to decode; moves the
                    elevation marker along with it."""
                    path_km = total_leg_km if arrived else float(remaining_km.iloc[0])
                    await _set_elev(1.0 if arrived else 1.0 - rem_m / (path_km * 1000.0) if path_km > 0 else 0.0)
                    if themed:
                        await _show_themed(rem_m, arrived)
                    if hud_card_png is None:
                        return
                    key = (int(round(rem_m)), int(rem_min), arrived)
                    src = hud_card_cache.get(key)
                    if src is None:
                        # Walking frames count down the smoothed path, the arrival frame is the raw leg.
                        path_m = (total_leg_km if arrived else float(remaining_km.iloc[0])) * 1000.0
                        share = min(1.0, key[0] / path_m) if path_m > 0 else 1.0
                        png = hud_card_png(key[0] / 1000.0, key[1] * 60.0, arrived, share)
                        src = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
                        hud_card_cache[key] = src
                    if hud_card_shown[0] == src:
                        return
                    hud_card_shown[0] = src
                    await page.evaluate(
                        """async (src) => {
                            const img = document.getElementById('hud-card-img');
                            if (!img) return;
                            img.src = src;
                            try { await img.decode(); } catch (e) {}
                        }""",
                        src,
                    )

                all_trail_points = df_raw[["lon", "lat"]].values.tolist()
                headings = _walk_headings(
                    smooth_df["lon"].tolist(), smooth_df["lat"].tolist(),
                    float(tuning.RESIDENTIAL_COMPASS_HEADING_WINDOW_M),
                )

                def _needle_js(index: int) -> str:
                    deg = headings[min(index, len(headings) - 1)] if headings else 0.0
                    point, deg_text = _heading_label(deg).split(" ", 1)
                    return (
                        "const np = document.getElementById('hud-compass-pointer');"
                        f" if (np) np.setAttribute('transform', 'rotate({deg} 60 60)');"
                        " const nd = document.getElementById('hud-compass-letter');"
                        f" if (nd) nd.textContent = {json.dumps(point)};"
                        " const nl = document.getElementById('hud-compass-label');"
                        f" if (nl) nl.textContent = {json.dumps(deg_text)};"
                    )

                await page.evaluate(f"() => {{ {_needle_js(0)} }}")

                # Themed HUD: every picture the walk can show is drawn now, then swapped in as the numbers change.
                themed_now: Dict[str, Any] = {"index": 0, "window": (0, len(banner_items) - 1)}
                if themed:
                    def _nearest(lat, lon) -> int:
                        return int(((smooth_df["lat"] - lat) ** 2 + (smooth_df["lon"] - lon) ** 2).to_numpy().argmin())

                    whole_km = float(remaining_km.iloc[0]) if len(remaining_km) else 0.0
                    shares = [1.0 - float(km) / whole_km if whole_km > 0 else 0.0 for km in remaining_km]
                    passed_at: List[int] = []
                    windows = [themed_now["window"]]
                    if banner_stop_items and _stopby_frames_ok:
                        for s in stopby_chain:
                            passed_at.append(max(_nearest(s[2], s[3]), passed_at[-1] if passed_at else 0))
                        ends = banner_stop_items + [len(banner_items) - 1]
                        windows = [(banner_stop_items[k - 1] if k else 0, end) for k, end in enumerate(ends)]
                        themed_now["window"] = windows[0]
                    named = [lm for lm in (landmarks or []) if lm.get("label")]
                    places = themed.places_of(
                        banner_items, dest_label, chain_badges or (None, None),
                        {str(lm["label"]) for lm in named if not lm.get("connect_to_route")})
                    via_glyphs = [places[i].glyph for i in banner_stop_items]
                    await asyncio.to_thread(
                        themed.prepare, output_size, places,
                        [(shares[i], glyph) for i, glyph in zip(passed_at, via_glyphs)], shares, headings, windows,
                        bool(tuning.RESIDENTIAL_SHOW_COMPASS))
                    await themed.start(page)

                async def _show_themed(rem_m: float, arrived: bool) -> None:
                    """The themed cards for this moment; the elevation card rides above the progress rail."""
                    whole_m = float(remaining_km.iloc[0]) * 1000.0 if len(remaining_km) else 0.0
                    share = 1.0 if arrived else 1.0 - rem_m / whole_m if whole_m > 0 else 0.0
                    if arrived:
                        themed_now.update(index=len(headings) - 1, window=windows[-1])
                    heading = headings[max(0, min(themed_now["index"], len(headings) - 1))] if headings else 0.0
                    await themed.show(page, share, heading, themed_now["window"])
                    top = themed.rail_top()
                    if elev is not None and top is not None:
                        await page.evaluate(
                            """(bottom) => {
                                const card = document.getElementById('hud-elev-card');
                                if (card) card.style.bottom = bottom + 'px';
                            }""",
                            output_size[1] - top + 12 * themed.unit,
                        )

                c_trail = json.dumps(walker_color)
                c_glow = json.dumps(walker_color + [90])

                # Intro: opens on a true top-down shot (pitch 0, north-up,
                # zoomed out `topdown_zoom_delta` levels below the locked
                # whole-leg framing, centered exactly on the walker's start
                # marker -- a big establishing map) and eases zoom/position
                # in a bit into that locked framing (see `locked_lon`/
                # `locked_lat`/`locked_zoom`, computed once in
                # render_residential_leg_pydeck to fit the whole leg) before
                # the walker starts moving. Unlike the old chase-cam, the
                # camera then STAYS at this locked view for the entire main
                # loop below -- it never re-centers on the walker.
                intro_seconds = (
                    _glide_seconds(float(opening_view["zoom"]), locked_zoom)
                    if prior_trail and opening_view else topdown_transition_seconds
                )
                intro_frames = max(0, int(intro_seconds * fps))
                # Floored well above a country/region-scale zoom -- locked_zoom
                # is now a per-leg fit-to-path zoom (often much lower than the
                # old fixed follow_zoom=19 baseline this delta was originally
                # tuned against), so subtracting the full delta unclamped could
                # push a short leg's establishing shot out to a whole-Japan
                # view instead of a "zoomed out a bit" local one.
                topdown_zoom = max(
                    (locked_zoom if locked_zoom is not None else follow_zoom) - topdown_zoom_delta,
                    (locked_zoom if locked_zoom is not None else follow_zoom) - 1.5,
                    13.5,
                )
                if intro_frames > 0:
                    first_row = smooth_df.iloc[0]
                    rem_km0 = float(remaining_km.iloc[0])
                    rem_m0 = rem_km0 * 1000.0
                    rem_min0 = _remaining_minutes(rem_m0, rem_km0, travel_speed_kmh)
                    banner_text0, dist_text0 = _hud_text(
                        dest_label, rem_m0, arrive_threshold_m, mode=mode_hud["mode"], labels=hud_labels
                    )
                    walker_json0 = json.dumps([{"lon": first_row["lon"], "lat": first_row["lat"]}])

                    # Warm-up: jump straight to the pure top-down frame (t=0)
                    # and give Mapbox real time to fetch tiles at that much
                    # lower zoom (`topdown_zoom` vs. the `follow_zoom` used
                    # for the whole rest of the leg) before the eased
                    # descent starts sweeping through the zoom range one
                    # frame at a time -- without this, the per-frame 15ms
                    # wait below isn't enough for new tiles to load mid-
                    # sweep, and Mapbox paints whatever coarse placeholder
                    # tile it already has (a flat, wrongly-scaled block)
                    # for part of the transition. Held for a few frames so
                    # it also reads as a brief top-down establishing shot.
                    # A leg out of a return stop opens on the previous leg's last frame instead.
                    from_view = opening_view or {
                        "lon": first_row["lon"], "lat": first_row["lat"], "zoom": topdown_zoom, "pitch": 0.0,
                    }
                    def _departure_name_opacity(lon, lat, zoom, pitch) -> float:
                        # Zoomed out, its pill would sit on the destination's (placed for the walk's own view).
                        return _pill_opacity(*name_pills, (lon, lat, zoom, pitch), output_size) if name_pills else 1.0

                    warm_opacity = _departure_name_opacity(
                        from_view["lon"], from_view["lat"], from_view["zoom"], from_view["pitch"])
                    warm_js = f"""
                    if (window.deckgl) {{
                        window.deckgl.setProps({{
                            viewState: {{
                                longitude: {from_view["lon"]}, latitude: {from_view["lat"]},
                                zoom: {from_view["zoom"]}, pitch: {from_view["pitch"]}, bearing: 0,
                                transitionDuration: 0
                            }},
                            layers: (window.deckgl.props.layers || []).map(
                                l => l.id === 'leg-start-label' ? l.clone({{opacity: {warm_opacity}}}) : l)
                        }});
                    }}
                    """
                    await page.evaluate(warm_js)
                    # The cards are up from the first frame: a cut from the leg before showed one frame without them.
                    await _set_hud_card(rem_m0, rem_min0)
                    # 500ms wasn't reliably enough here -- the deck.gl
                    # canvas has ALSO just been sitting at its own INITIAL
                    # viewState (locked_zoom, a much tighter street-level
                    # framing -- see render_residential_leg_pydeck's own
                    # `view_state` construction) since page load, so this
                    # jump isn't just "one zoom step" like the per-frame
                    # sweep below worries about -- it can be several levels
                    # in one go. Too short a wait here left the destination-
                    # photo sequence right after this (which reuses this
                    # same still-settling frame as its own backdrop) reading
                    # as noticeably more zoomed-in than the establishing
                    # shot it's supposed to match once tiles finish loading.
                    await page.wait_for_timeout(1500)
                    warm_png = await page.screenshot(**_FRAME_SHOT)
                    # The brief establishing hold only when the leg opens on
                    # the map. A leg that opens on its departure photo goes
                    # straight to that fullscreen photo: the hold showed as a
                    # blink of bare map between the previous clip (the
                    # attraction photo) and the photo shrinking into place.
                    # The voice delay below is counted from the frames
                    # actually written, so it stays in sync either way.
                    # The leg opens on its DEPARTURE photo (fullscreen, shrinking
                    # onto the start pin); the destination photo only when the
                    # departure has none.
                    # opening_photo False (a leg to or from a return stop): no fullscreen photo, the map opens it.
                    # The previous leg ended with its photo card still up (hold_end_card): it rides along the slide.
                    carried = (opening_view or {}).get("card")
                    if not (carried and os.path.exists(str(carried.get("image") or ""))):
                        carried = None
                    if carried:
                        shutil.copy2(carried["image"], os.path.join(html_dir, "leg_photo_card_carried" + (os.path.splitext(carried["image"])[1] or ".jpg")))
                        await page.evaluate(
                            """([url, [left, top, w, h], [x1, y1], [x2, y2]]) => new Promise((resolve) => {
                                const img = document.createElement('img');
                                img.id = 'leg-carried-card';
                                img.src = url;
                                Object.assign(img.style, {
                                    position: 'fixed', zIndex: '999', left: left + 'px', top: top + 'px',  // under the HUD (1000): it slides past the banner
                                    width: w + 'px', height: h + 'px', objectFit: 'cover', borderRadius: '15px',
                                    boxShadow: '0 15px 35px rgba(0,0,0,0.4)',
                                });
                                document.body.appendChild(img);
                                const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
                                svg.id = 'leg-carried-leader';
                                Object.assign(svg.style, { position: 'fixed', inset: '0', width: '100vw', height: '100vh', zIndex: '998', pointerEvents: 'none' });
                                const line = document.createElementNS(svg.namespaceURI, 'line');
                                line.id = 'leg-carried-line';
                                Object.entries({ x1, y1, x2, y2, stroke: 'white', 'stroke-width': '3' }).forEach(([k, v]) => line.setAttribute(k, v));
                                svg.appendChild(line);
                                document.body.appendChild(svg);
                                if (img.decode) { img.decode().then(resolve).catch(resolve); }
                                else { img.onload = resolve; img.onerror = resolve; }
                                setTimeout(resolve, 2000);
                            })""",
                            [f"http://127.0.0.1:{port}/leg_photo_card_carried" + (os.path.splitext(carried["image"])[1] or ".jpg"),
                             carried["box"], carried["anchor"], carried["marker"]],
                        )
                        await _wait_for_paint(page)
                        warm_png = await page.screenshot(**_FRAME_SHOT)

                    async def _move_carried(lon, lat, zoom, pitch) -> None:
                        # The card keeps its place beside its pin while the map slides under it.
                        x0, y0 = _project_lonlat_to_px(*carried["lonlat"], from_view["lon"], from_view["lat"], from_view["zoom"], output_size, pitch=from_view["pitch"])
                        x1, y1 = _project_lonlat_to_px(*carried["lonlat"], lon, lat, zoom, output_size, pitch=pitch)
                        await page.evaluate(
                            """([dx, dy, [left, top], [ax, ay], [mx, my]]) => {
                                const img = document.getElementById('leg-carried-card');
                                if (img) { img.style.left = (left + dx) + 'px'; img.style.top = (top + dy) + 'px'; }
                                const line = document.getElementById('leg-carried-line');
                                if (line) {
                                    line.setAttribute('x1', ax + dx); line.setAttribute('y1', ay + dy);
                                    line.setAttribute('x2', mx + dx); line.setAttribute('y2', my + dy);
                                }
                            }""",
                            [x1 - x0, y1 - y0, carried["box"][:2], carried["anchor"], carried["marker"]],
                        )

                    opening_marker_px = _opening_marker_px(
                        (smooth_df.iloc[0]["lon"], smooth_df.iloc[0]["lat"]), opening_view, output_size,
                    )
                    if not opening_photo or (not dest_popup_image and not start_popup_image):
                        # From the previous leg's own last frame: one frame, no establishing hold.
                        for _ in range(1 if opening_view else max(1, int(0.3 * fps))):
                            await _write_frame(warm_png)
                    elif start_popup_image:
                        await _play_leg_photo_card(
                            start_popup_image, start_popup_freeze_seconds, "start", marker_px=opening_marker_px,
                            view=(from_view["lon"], from_view["lat"], from_view["zoom"], from_view["pitch"]),
                        )
                    elif dest_popup_image:
                        await _play_leg_photo_card(
                            dest_popup_image, dest_popup_freeze_seconds, "dest_opening", marker_px=opening_marker_px,
                            view=(from_view["lon"], from_view["lat"], from_view["zoom"], from_view["pitch"]),
                        )

                    for i in range(intro_frames):
                        t = _ease_in_out_cubic((i + 1) / intro_frames)
                        pitch = from_view["pitch"] + (follow_pitch - from_view["pitch"]) * t
                        bearing = 0.0
                        lon, lat, zoom = _glide_view(
                            (from_view["lon"], from_view["lat"], from_view["zoom"]),
                            (locked_lon, locked_lat, locked_zoom), t)
                        js = f"""
                        if (window.deckgl) {{
                            const currentLayers = window.deckgl.props.layers || [];
                            // Pins/dots redrawn above the route line, and name
                            // pills above THOSE -- otherwise whichever line/dot
                            // layer happens to be re-appended after them each
                            // frame would paint straight over them.
                            const fade = l => l.id.startsWith('prior-trail') ? l.clone({{opacity: {_prior_trail_opacity(i, intro_frames)}}})
                                : l.id === 'leg-start-label' ? l.clone({{opacity: {_departure_name_opacity(lon, lat, zoom, pitch)}}}) : l;
                            const labelLayers = currentLayers.filter(l => l.id.includes('label')).map(fade);
                            const pinLayers = currentLayers.filter(l => !l.id.includes('label') && (l.id.includes('pin') || l.id.includes('dots'))).map(fade);
                            const staticLayers = currentLayers.filter(l => !['walker-trail', 'walker-dot', 'walker-halo'].includes(l.id) && !l.id.includes('label') && !l.id.includes('pin') && !l.id.includes('dots'))
                                .map(fade);
                            const newHalo = new deck.ScatterplotLayer({{
                                id: 'walker-halo', data: {walker_json0},
                                getPosition: d => [d.lon, d.lat], getFillColor: {c_glow},
                                getRadius: 6, radiusMinPixels: 26
                            }});
                            const newDot = new deck.ScatterplotLayer({{
                                id: 'walker-dot', data: {walker_json0},
                                getPosition: d => [d.lon, d.lat], getFillColor: [255, 255, 255, 255],
                                getLineColor: {c_trail}, stroked: true, lineWidthMinPixels: 4,
                                getRadius: 2, radiusMinPixels: 12
                            }});
                            window.deckgl.setProps({{
                                viewState: {{
                                    longitude: {lon}, latitude: {lat},
                                    zoom: {zoom}, pitch: {pitch}, bearing: {bearing},
                                    transitionDuration: 0
                                }},
                                layers: [...staticLayers, newHalo, newDot, ...pinLayers, ...labelLayers]
                            }});
                            document.getElementById('hud-banner-text').textContent = {json.dumps(banner_text0)};
                            document.getElementById('hud-time').textContent = {json.dumps(hud_minutes.format(n=rem_min0))};
                            document.getElementById('hud-dist').textContent = {json.dumps(dist_text0)};
                            {_needle_js(0)}
                        }}
                        """
                        await page.evaluate(js)
                        await _set_hud_card(rem_m0, rem_min0)
                        if carried:
                            await _move_carried(lon, lat, zoom, pitch)
                        await page.wait_for_timeout(50)
                        png_bytes = await page.screenshot(**_FRAME_SHOT)
                        await _write_frame(png_bytes)
                    if carried:
                        # Slid into place: a short beat, then the card fades and the walk starts.
                        hold_png = await page.screenshot(**_FRAME_SHOT)
                        for _ in range(int(tuning.LEG_CARRIED_CARD_HOLD_SECONDS * fps)):
                            await _write_frame(hold_png)
                        fade_frames = max(1, int(tuning.LEG_PHOTO_FADE_SECONDS * fps))
                        for i in range(fade_frames):
                            await page.evaluate(
                                """(alpha) => {
                                    for (const id of ['leg-carried-card', 'leg-carried-leader']) {
                                        const el = document.getElementById(id);
                                        if (el) el.style.opacity = alpha;
                                    }
                                }""",
                                1.0 - (i + 1) / fade_frames,
                            )
                            await _write_frame(await page.screenshot(**_FRAME_SHOT))
                        await page.evaluate(
                            "() => ['leg-carried-card', 'leg-carried-leader'].forEach((id) => document.getElementById(id)?.remove())"
                        )

                if prior_trail and intro_frames == 0:
                    await page.evaluate(
                        "window.deckgl && window.deckgl.setProps({layers: (window.deckgl.props.layers || [])"
                        ".filter(l => !l.id.startsWith('prior-trail'))})")

                # Connected stop-by photo pauses (see render_residential_leg_
                # pydeck's `landmarks` docstring): a merged-in stop-by with
                # "connectToRoute" true AND its own photo gets a full
                # fullscreen-pause moment the instant the walker reaches it,
                # not just the plain static dot every other landmark gets.
                # Triggered on whichever walking-loop frame's own position
                # lands closest to that stop-by's coordinates.
                stopby_triggers: Dict[int, Dict] = {}
                _stopby_candidates = []
                # Off-route stop-bys shown without walking, in order, right after the stop they pop up at
                # ("pops_after": "" = the departure stop, else that connected stop-by's waypoint id).
                followers = [
                    lm for lm in (landmarks or [])
                    if lm.get("connect_to_route") and lm.get("popup_image") and lm.get("pops_after") is not None
                ]

                async def _ease_view(frm, to, seconds: float) -> None:
                    """Flies the camera from view `frm` to `to` ((lon, lat, zoom)), pulling out a little on the way."""
                    n = max(1, int(seconds * fps))
                    dip = min(1.0, abs(to[2] - frm[2]) + 0.5)
                    for i in range(n):
                        t = _ease_in_out_cubic((i + 1) / n)
                        lon, lat, zoom = (a + (b - a) * t for a, b in zip(frm, to))
                        zoom -= dip * math.sin(math.pi * t)
                        await page.evaluate(
                            f"window.deckgl && window.deckgl.setProps({{viewState: {{longitude: {lon}, latitude: {lat}, "
                            f"zoom: {zoom}, pitch: {follow_pitch}, bearing: 0, transitionDuration: 0}}}})"
                        )
                        await page.wait_for_timeout(30)
                        await _write_frame(await page.screenshot(**_FRAME_SHOT))

                def _off_screen_at(lon, lat) -> bool:
                    x, y = _project_lonlat_to_px(lon, lat, locked_lon, locked_lat, locked_zoom, output_size, pitch=follow_pitch)
                    w, h = output_size
                    top, bottom = _leg_bands(themed, output_size, bottom_reserve_px)
                    return not (0.08 * w <= x <= 0.92 * w and top <= y <= h - bottom)

                def _off_screen(lm) -> bool:
                    return _off_screen_at(lm["lon"], lm["lat"])

                async def _banner_to(label) -> None:
                    """The next-stop card turns to the stop-by popping up without a walk to it (a place the card does
                    not list, a closed one, changes nothing)."""
                    k = next((n for n, i in enumerate(banner_stop_items) if banner_items[i][0] == label), None)
                    if k is None:
                        return
                    first, last = _banner_window(banner_stop_items, len(banner_items) - 1, k)
                    banner_stretch["passed"] = k
                    themed_now.update(window=(first, last))
                    await page.evaluate(f"() => {{ if (window.__chainWindow) window.__chainWindow({first}, {last}); }}")
                    if themed:
                        await _show_themed(float(remaining_km.iloc[themed_now["index"]]) * 1000.0, False)

                async def _play_followers(after: str, tag) -> None:
                    group = [lm for lm in followers if lm.get("pops_after") == after]
                    view = (locked_lon, locked_lat, locked_zoom)
                    # A stop-by off the locked frame: fly over to show it and its stop, then back to the route.
                    if any(lm.get("lat") is not None and _off_screen(lm) for lm in group):
                        anchor = next((a for a in followers + list(landmarks or []) if after and a.get("waypoint_id") == after), None)
                        here = (anchor["lon"], anchor["lat"]) if anchor else (smooth_df["lon"].iloc[0], smooth_df["lat"].iloc[0])
                        pts = [here] + [(lm["lon"], lm["lat"]) for lm in group if lm.get("lat") is not None]
                        view = _fit_view_for_path(
                            [p[0] for p in pts], [p[1] for p in pts], output_size, padding_frac=0.2, pitch=follow_pitch,
                            top_margin_px=_leg_bands(themed, output_size, bottom_reserve_px)[0],
                            bottom_margin_px=_leg_bands(themed, output_size, bottom_reserve_px)[1],
                        )
                        view = (view[0], view[1], min(view[2], locked_zoom + 1.0))
                        await _ease_view((locked_lon, locked_lat, locked_zoom), view, tuning.STOPBY_CAMERA_MOVE_SECONDS)
                    for k, lm in enumerate(group):
                        wait_s = float(lm.get("wait_seconds") or 0.0)
                        cuts_before = frame_state["cuts"]
                        await _banner_to(lm.get("label"))
                        if lm.get("quiet") and lm.get("lat") is not None:
                            _ring(lm["lon"], lm["lat"], bool(lm.get("inaccessible")), view)
                        await _play_stopby_photo_pause(
                            page, _write_frame, _cut_to_new_clip, fps, html_dir, port,
                            lm, *view, output_size, f"{tag}_{k}",
                            pitch=follow_pitch,
                            **_quiet_card(lm),
                            small_hold_seconds=_card_hold(wait_s if wait_s > 0 else None, lm.get("narration_audio_seconds")),
                        )
                        if frame_state["cuts"] > cuts_before:
                            await _open_piece()
                    if view != (locked_lon, locked_lat, locked_zoom):
                        await _ease_view(view, (locked_lon, locked_lat, locked_zoom), tuning.STOPBY_CAMERA_MOVE_SECONDS)

                for lm in (landmarks or []):
                    if not (lm.get("connect_to_route") and lm.get("popup_image")) or lm.get("pops_after") is not None:
                        continue
                    lm_lat, lm_lon = lm.get("lat"), lm.get("lon")
                    if lm_lat is None or lm_lon is None:
                        continue
                    sq_dist = (smooth_df["lat"] - lm_lat) ** 2 + (smooth_df["lon"] - lm_lon) ** 2
                    _stopby_candidates.append((lm, sq_dist))
                # Assigned nearest-landmark-first, each claiming the closest
                # frame index not already taken -- two connected stop-bys
                # close enough together to share the same idxmin() used to
                # both just get `stopby_triggers[idx] = lm`, so the second
                # one's write silently clobbered the first: that waypoint's
                # photo pause never fired at all, only the other one's did
                # (at ITS OWN, different marker position) -- looking exactly
                # like "the popup shown isn't for this waypoint".
                for lm, sq_dist in sorted(_stopby_candidates, key=lambda pair: pair[1].min()):
                    for idx in sq_dist.to_numpy().argsort():
                        idx = int(idx)
                        if idx not in stopby_triggers:
                            stopby_triggers[idx] = lm
                            break

                # Unconnected landmarks with their own photo (the route only
                # passes NEAR these -- see `landmarks` docstring): a small
                # pip card pops in beside the marker as the walker nears it
                # and fades back out, via `_play_stopby_photo_pause`'s own
                # `pip_only` path -- brief, no fullscreen growth, no leg
                # cut, unlike a connected stop-by's arrival. Shares the same
                # nearest-index assignment as stopby_triggers above (and the
                # same taken-index set, so a landmark sitting right beside a
                # connected stop-by's own trigger point never clobbers it).
                pip_triggers: Dict[int, Dict] = {}
                _pip_candidates = []
                # Street view cards with {view} cues pop in on the voice instead (below): the n-th second of the
                # current piece's narration, counted from where it starts in the clip.
                waiting = {id(lm) for _, lm, _ in wait_spots}
                timed_views = sorted(
                    (lm for lm in landmarks or [] if lm.get("show_seconds") is not None and id(lm) not in waiting),
                    key=lambda lm: (lm["piece"], lm["show_seconds"]),
                )
                # {view wait}: the walk plan brings the walker to the spot on the cue; the card holds it there.
                wait_triggers: Dict[int, Tuple[Dict, float]] = {}
                for walked_s, lm, hold_s in wait_spots:
                    k = min(len(smooth_df) - 1, int(round(walked_s * fps)))
                    while k in stopby_triggers or k in wait_triggers:
                        k += 1
                    wait_triggers[k] = (lm, hold_s)
                voice = {"piece": 0, "start": None}

                def _voice_from(offset_seconds: float) -> None:
                    voice["piece"], voice["start"] = frame_state["cuts"], frame_state["clip_start"] + offset_seconds * fps

                def _card_hold(planned_s, audio_seconds, pop_s: float = 0.3):
                    """The small card's hold before it grows fullscreen: the planned wait, or longer while this
                    piece's voice is still talking (the trigger frame or a one-pace leg can arrive before it ends)."""
                    left = 0.0
                    if voice["start"] is not None and audio_seconds:
                        left = (voice["start"] + float(audio_seconds) * fps - frame_state["count"]) / fps - pop_s
                    hold = max(float(planned_s or 0.0), left)
                    return hold if hold > 0 else (None if planned_s is None else 0.0)

                async def _open_piece() -> None:
                    """A new piece's opening is over: hold its last frame until the piece's {start}, as the leg's
                    first piece does, and record the voice delay beside the clip."""
                    lead = (frame_state["count"] - frame_state["clip_start"]) / fps
                    cue = _piece_lead(piece_start_cues, frame_state["cuts"])
                    if lead < cue and frame_state["last"] is not None:
                        for _ in range(int(round((cue - lead) * fps))):
                            await _write_frame(frame_state["last"])
                    write_audio_offset(proc_ref["real_path"], max(0.0, lead - cue))
                    _voice_from(max(0.0, lead - cue))
                    logger.info("Piece opening %.2fs, {start} cue %.2fs -> narration delayed %.2fs.", lead, cue, max(0.0, lead - cue))

                for lm in (landmarks or []):
                    if lm.get("connect_to_route") or not lm.get("popup_image") or lm.get("show_seconds") is not None:
                        continue
                    lm_lat, lm_lon = lm.get("lat"), lm.get("lon")
                    if lm_lat is None or lm_lon is None:
                        continue
                    sq_dist = (smooth_df["lat"] - lm_lat) ** 2 + (smooth_df["lon"] - lm_lon) ** 2
                    _pip_candidates.append((lm, sq_dist))
                _taken_indices = set(stopby_triggers) | set(wait_triggers)
                for lm, sq_dist in sorted(_pip_candidates, key=lambda pair: pair[1].min()):
                    for idx in sq_dist.to_numpy().argsort():
                        idx = int(idx)
                        if idx not in _taken_indices:
                            pip_triggers[idx] = lm
                            _taken_indices.add(idx)
                            break

                # Every trigger index on this leg, connected or not, in
                # order. A pip popup now keeps the walker moving through
                # real path frames while its card is up (see
                # `_play_stopby_photo_pause`'s pip_only branch) -- with two
                # trigger points close together (an unconnected landmark
                # sitting right before a connected stop-by, say), that walk-
                # through could otherwise land PAST the next trigger's own
                # index before the outer loop ever checks it, silently
                # skipping that stop-by's pause/cut entirely. Passed to the
                # pip call below as a hard ceiling so it never advances past
                # whatever comes next.
                all_trigger_indices = sorted(set(stopby_triggers) | set(pip_triggers) | set(wait_triggers))
                route_lonlat = list(zip(smooth_df["lon"], smooth_df["lat"]))
                route_lonlat += [(p[1], p[0]) for p in prior_trail or []]  # cards keep off the line already walked too

                # remaining_km's own total (its value at frame 0, before any
                # distance has been walked) -- the SMOOTH path's cumulative
                # length, which is not necessarily equal to total_leg_km (the
                # RAW polyline's length): linearly resampling lon/lat between
                # sparse raw points cuts corners on any sharp turn or loop,
                # shortening (or occasionally lengthening) the smooth path
                # relative to the raw one. On a leg with a tight loop (like a
                # small-island stop-by circuit) that gap can be large enough
                # that subtracting a SMOOTH remaining-distance from the RAW
                # total below would land on the wrong raw point entirely --
                # exactly where bisect crosses the loop's densely-packed raw
                # points, a small km error jumps `n_pts` by a visible chunk,
                # reading as the blue trail blinking ahead of (or behind) the
                # walker dot right at the loop.
                smooth_total_km = float(remaining_km.iloc[0]) if len(remaining_km) else 0.0

                frame_total = len(smooth_df)
                last_png_bytes = None
                crashed = False

                # The frame where the walker is nearest each stop-by (never before the one ahead of it): the banner
                # moves on to the next stretch from there. [] = no switching.
                banner_pass: List[int] = []
                if banner_stop_items and _stopby_frames_ok:
                    for s in stopby_chain:
                        near = int(((smooth_df["lat"] - s[2]) ** 2 + (smooth_df["lon"] - s[3]) ** 2).to_numpy().argmin())
                        banner_pass.append(max(near, banner_pass[-1] if banner_pass else 0))
                banner_stretch = {"passed": 0}

                # {frame: places with nothing to tell the walker is nearest there}; one popping up without a walk
                # to it rings as its card does (_play_followers).
                ring_at: Dict[int, List[Dict]] = {}
                for lm in landmarks or []:
                    if lm.get("quiet") and lm.get("pops_after") is None and lm.get("lat") is not None:
                        near = ((smooth_df["lat"] - lm["lat"]) ** 2 + (smooth_df["lon"] - lm["lon"]) ** 2)
                        ring_at.setdefault(int(near.to_numpy().argmin()), []).append(lm)

                async def _draw_walker_frame(index: int):
                    """Draws/writes exactly one walking frame at `index` and
                    returns its PNG bytes, or None if ffmpeg crashed (sets
                    the enclosing `crashed` flag too). Pulled out of the
                    main loop below so a pip popup's own advance-while-
                    showing-the-card beat (see `_play_stopby_photo_pause`)
                    can call this too, instead of freezing the walker."""
                    nonlocal crashed
                    for at in [at for at in ring_at if at <= index]:
                        for lm in ring_at.pop(at):
                            _ring(lm["lon"], lm["lat"], bool(lm.get("inaccessible")))
                    themed_now["index"] = index
                    row = smooth_df.iloc[index]
                    rem_km = float(remaining_km.iloc[index])
                    # Trail must end exactly where the walker dot actually is
                    # -- picking raw points by ANIMATION-FRAME fraction (the
                    # old `index / total_frames` approach) assumes frames and
                    # raw route points advance in lockstep, which they don't
                    # (smooth_df is a separately time-based resampling), so
                    # the blue trail could visibly run ahead of or behind the
                    # dot. Selecting raw points by actual DISTANCE traveled
                    # so far, then appending the dot's own real position as
                    # the trail's final vertex, keeps the two in exact sync --
                    # but only once that traveled distance is expressed as a
                    # FRACTION of the smooth path's own total and rescaled
                    # onto the raw path's total (see smooth_total_km above),
                    # rather than mixed directly across the two different
                    # length scales.
                    traveled_frac = max(0.0, min(1.0, 1.0 - rem_km / smooth_total_km)) if smooth_total_km > 0 else 0.0
                    traveled_km = traveled_frac * (total_leg_km or 0.0)
                    n_pts = bisect.bisect_right(leg_dist_km, traveled_km) if leg_dist_km else 0
                    active_trail = all_trail_points[:n_pts] + [[row["lon"], row["lat"]]]
                    trail_geojson = json.dumps(
                        _route_gradient_feature(active_trail, [c[:3] + [255] for c in segment_colors])
                        if segment_colors else _route_linestring_feature(active_trail, line_color=walker_color)
                    ) if len(active_trail) >= 2 else json.dumps({"type": "FeatureCollection", "features": []})
                    walker_json = json.dumps([{"lon": row["lon"], "lat": row["lat"]}])

                    rem_m = rem_km * 1000.0
                    rem_min = _remaining_minutes(rem_m, rem_km, travel_speed_kmh)
                    banner_text, dist_text = _hud_text(
                        dest_label, rem_m, arrive_threshold_m, mode=mode_hud["mode"], labels=hud_labels
                    )
                    stretch_js = ""
                    if banner_pass:
                        passed = _stops_passed(banner_pass, index)
                        if passed != banner_stretch["passed"]:
                            banner_stretch["passed"] = passed
                            first, last = _banner_window(banner_stop_items, len(banner_items) - 1, passed)
                            stretch_js = f"if (window.__chainWindow) window.__chainWindow({first}, {last});"
                            themed_now.update(window=(first, last))
                    js = f"""
                    {stretch_js}
                    if (window.deckgl) {{
                        const currentLayers = window.deckgl.props.layers || [];
                        const afterRemoval = currentLayers.filter(l => !['walker-trail', 'walker-dot', 'walker-halo'].includes(l.id));
                        // Pins/dots redrawn above the route line, and name
                        // pills above THOSE -- otherwise whichever line/dot
                        // layer happens to be re-appended after them each
                        // frame would paint straight over them.
                        const labelLayers = afterRemoval.filter(l => l.id.includes('label'));
                        const pinLayers = afterRemoval.filter(l => !l.id.includes('label') && (l.id.includes('pin') || l.id.includes('dots')));
                        const staticLayers = afterRemoval.filter(l => !l.id.includes('label') && !l.id.includes('pin') && !l.id.includes('dots'));
                        const newTrail = new deck.GeoJsonLayer({{
                            id: 'walker-trail', data: {trail_geojson},
                            stroked: true, filled: false, getLineColor: d => d.properties.line_color,
                            lineWidthScale: 1, lineWidthMinPixels: {line_thickness}
                        }});
                        const newHalo = new deck.ScatterplotLayer({{
                            id: 'walker-halo', data: {walker_json},
                            getPosition: d => [d.lon, d.lat], getFillColor: {c_glow},
                            getRadius: 6, radiusMinPixels: 26
                        }});
                        const newDot = new deck.ScatterplotLayer({{
                            id: 'walker-dot', data: {walker_json},
                            getPosition: d => [d.lon, d.lat], getFillColor: [255, 255, 255, 255],
                            getLineColor: {c_trail}, stroked: true, lineWidthMinPixels: 4,
                            getRadius: 2, radiusMinPixels: 12
                        }});
                        // Camera is locked for the whole leg (see the intro's
                        // zoom-in above) -- no viewState here, so deck.gl just
                        // keeps whatever view the intro left it at instead of
                        // re-centering on the walker every frame.
                        window.deckgl.setProps({{
                            layers: [...staticLayers, newTrail, newHalo, newDot, ...pinLayers, ...labelLayers]
                        }});
                        document.getElementById('hud-banner-text').textContent = {json.dumps(banner_text)};
                        document.getElementById('hud-time').textContent = {json.dumps(hud_minutes.format(n=rem_min))};
                        document.getElementById('hud-dist').textContent = {json.dumps(dist_text)};
                        {_needle_js(index)}
                    }}
                    """
                    await page.evaluate(js)
                    await _set_hud_card(rem_m, rem_min)
                    await _wait_for_paint(page)
                    png_bytes = await page.screenshot(**_FRAME_SHOT)
                    try:
                        await _write_frame(png_bytes)
                    except Exception as e:
                        logger.error(f"[ERROR] FFmpeg crashed: {e}")
                        crashed = True
                        return None
                    return png_bytes

                # The opening is over: the walker starts moving on the next
                # frame. Line the narration up with that moment (see
                # start_cue_seconds) and record the delay beside the clip.
                lead_in = frame_state["count"] / fps
                cue = float(start_cue_seconds) if start_cue_seconds is not None else 0.0
                if lead_in < cue and frame_state["last"] is not None:
                    for _ in range(int(round((cue - lead_in) * fps))):
                        await _write_frame(frame_state["last"])
                write_audio_offset(output_path, max(0.0, lead_in - cue))
                _voice_from(max(0.0, lead_in - cue))
                logger.info(
                    "Leg opening %.2fs, {start} cue %s -> narration delayed %.2fs.",
                    lead_in, f"{cue:.2f}s" if start_cue_seconds is not None else "none",
                    max(0.0, lead_in - cue),
                )

                index = 0
                while index < frame_total and not crashed:
                    png_bytes = await _draw_walker_frame(index)
                    if png_bytes is None:
                        break
                    last_png_bytes = png_bytes
                    # Throttled (every 5 frames, not every single one) so
                    # the CLI's live status line actually moves DURING a
                    # leg's render instead of sitting frozen on whatever
                    # static "rendering leg N" text route2vdo.py's own
                    # per-leg tracker call left it on for the whole
                    # multi-minute walk.
                    if index % 5 == 0 or index == frame_total - 1:
                        pct = int(100 * (index + 1) / frame_total) if frame_total else 100
                        tracker.show(f"{dest_label}: walking frame {index + 1}/{frame_total} ({pct}%)")
                    row = smooth_df.iloc[index]

                    if index == 0:
                        await _play_followers("", "start")

                    stopby_lm = stopby_triggers.get(index)
                    if stopby_lm is not None:
                        # Arrived early: the walker stands here, with the small
                        # photo card up, until this piece's narration is done;
                        # then the card grows to fullscreen.
                        # (the small photo card is up while it waits)
                        wait_s = float(stopby_lm.get("wait_seconds") or 0.0)
                        cuts_before = frame_state["cuts"]
                        await _play_stopby_photo_pause(
                            page, _write_frame, _cut_to_new_clip, fps, html_dir, port,
                            stopby_lm, locked_lon, locked_lat, locked_zoom, output_size, index,
                            pitch=follow_pitch,
                            **_quiet_card(stopby_lm),
                            small_hold_seconds=_card_hold(
                                wait_s if wait_s > 0 else None, stopby_lm.get("narration_audio_seconds"),
                            ),
                        )
                        if any(lm.get("pops_after") == stopby_lm.get("waypoint_id") for lm in followers):
                            if frame_state["cuts"] > cuts_before:
                                await _open_piece()
                            await _play_followers(stopby_lm.get("waypoint_id"), index)

                        # Glide to the NEXT segment's framing for the new clip.
                        # (the piece's opening - photo beat and hop - is measured
                        # below, once the hop is done, as this piece's voice delay)
                        future_indices = [k for k in stopby_triggers if k > index]
                        if future_indices:
                            next_index = min(future_indices)
                            next_lm = stopby_triggers[next_index]
                            n_lat, n_lon = next_lm.get("lat"), next_lm.get("lon")
                        else:
                            n_lat, n_lon = dest_lat, dest_lon
                            
                        if n_lat is not None and n_lon is not None:
                            sq_dist_curr = (df_raw["lat"] - row["lat"]) ** 2 + (df_raw["lon"] - row["lon"]) ** 2
                            curr_df_idx = int(sq_dist_curr.idxmin())
                            sq_dist_next = (df_raw["lat"] - n_lat) ** 2 + (df_raw["lon"] - n_lon) ** 2
                            next_df_idx = int(sq_dist_next.idxmin())
                            
                            next_fit_lons, next_fit_lats = _framed_points(df_raw, curr_df_idx, next_df_idx + 2, landmarks)
                            # Only move when the next stretch doesn't already fit the current frame.
                            if next_fit_lons and any(_off_screen_at(lo, la) for lo, la in zip(next_fit_lons, next_fit_lats)):
                                new_lon, new_lat, new_zoom = _fit_view_for_path(
                                    next_fit_lons, next_fit_lats, output_size,
                                    padding_frac=tuning.LEG_FRAME_PADDING, pitch=follow_pitch,
                                    bottom_margin_px=_leg_bands(themed, output_size, bottom_reserve_px)[1],
                                    top_margin_px=_leg_bands(themed, output_size, bottom_reserve_px)[0],
                                )
                                # Lock max zoom to prevent zooming in too much on short segments
                                new_zoom = min(new_zoom, tuning.LEG_FRAME_MAX_ZOOM)
                                new_lon, new_lat, new_zoom = _view_keeping_pin(
                                    (new_lon, new_lat, new_zoom), next_fit_lons, next_fit_lats, (dest_lon, dest_lat),
                                    output_size, pitch=follow_pitch, padding_frac=tuning.LEG_FRAME_PADDING,
                                    bottom_margin_px=_leg_bands(themed, output_size, bottom_reserve_px)[1],
                                    top_margin_px=_leg_bands(themed, output_size, bottom_reserve_px)[0],
                                )
                                
                                hop_frames = max(1, int(tuning.STOPBY_PIECE_HOP_SECONDS * fps))
                                views = _piece_glide(
                                    (locked_lon, locked_lat, locked_zoom), (new_lon, new_lat, new_zoom), hop_frames,
                                )
                                for pan_lon, pan_lat, pan_zoom in views:
                                    js_hop = f"""
                                    if (window.deckgl) {{
                                        window.deckgl.setProps({{
                                            viewState: {{
                                                longitude: {pan_lon}, latitude: {pan_lat},
                                                zoom: {pan_zoom}, pitch: {follow_pitch}, bearing: 0.0,
                                                transitionDuration: 0
                                            }}
                                        }});
                                    }}"""
                                    await page.evaluate(js_hop)
                                    await _wait_for_paint(page)
                                    png_bytes = await page.screenshot(**_FRAME_SHOT)
                                    await _write_frame(png_bytes)
                                
                                locked_lon, locked_lat, locked_zoom = views[-1]

                        if frame_state["cuts"] > cuts_before:
                            await _open_piece()

                    while timed_views and timed_views[0]["piece"] < voice["piece"]:
                        timed_views.pop(0)  # its piece is over before the voice got there
                    if (
                        timed_views and voice["start"] is not None and timed_views[0]["piece"] == voice["piece"]
                        and (frame_state["count"] - voice["start"]) / fps >= timed_views[0]["show_seconds"]
                    ):
                        view_lm = timed_views.pop(0)
                        index = await _play_stopby_photo_pause(
                            page, _write_frame, _cut_to_new_clip, fps, html_dir, port,
                            view_lm, locked_lon, locked_lat, locked_zoom, output_size, index,
                            pitch=follow_pitch, pip_only=True,
                            advance_frame=_draw_walker_frame, frame_index=index + 1,
                            frame_total=next((k for k in all_trigger_indices if k > index), frame_total),
                            avoid_lonlat=route_lonlat,
                            hold_seconds=view_lm["hide_seconds"] - view_lm["show_seconds"],
                        )
                        continue

                    wait_lm, wait_hold = wait_triggers.pop(index, (None, 0.0))
                    if wait_lm is not None:
                        # No advance_frame: the walker stands still while the voice talks about the view.
                        await _play_stopby_photo_pause(
                            page, _write_frame, _cut_to_new_clip, fps, html_dir, port,
                            wait_lm, locked_lon, locked_lat, locked_zoom, output_size, index,
                            pitch=follow_pitch, pip_only=True, avoid_lonlat=route_lonlat,
                            hold_seconds=wait_hold,
                        )
                        continue

                    pip_lm = pip_triggers.get(index)
                    if pip_lm is not None:
                        # Unconnected landmark: no camera hop, and no leg cut unless it is a stop-by with a
                        # narration piece of its own (a street photo is "passing" and never cuts) --
                        # the walker keeps moving under the pip card itself
                        # (see `_play_stopby_photo_pause`'s pip_only branch),
                        # so it hands back whichever frame index it actually
                        # got to instead of the one it started on. Capped at
                        # the NEXT trigger's own index (see
                        # `all_trigger_indices`) so a nearby stop-by right
                        # after this pip never gets walked straight past.
                        next_trigger = next(
                            (k for k in all_trigger_indices if k > index), frame_total
                        )
                        cuts_before = frame_state["cuts"]
                        index = await _play_stopby_photo_pause(
                            page, _write_frame, _cut_to_new_clip, fps, html_dir, port,
                            pip_lm, locked_lon, locked_lat, locked_zoom, output_size, index,
                            pitch=follow_pitch, pip_only=True,
                            advance_frame=_draw_walker_frame, frame_index=index + 1, frame_total=next_trigger,
                            avoid_lonlat=route_lonlat,
                        )
                        # It cut: this new piece needs its own voice delay, or the one beside it stays whatever
                        # an earlier render left there (a stale sidecar made that piece's narration start late).
                        if frame_state["cuts"] > cuts_before:
                            await _open_piece()
                        continue

                    index += 1

                # A voice-timed photo shows only while the walk is going: say which ones the walk ended before.
                for lm in timed_views:
                    logger.warning("{view} photo '%s' is due %.1f s into the voice, after the walker arrives; not "
                                   "shown. Move its {view} earlier.", lm.get("label") or "", lm["show_seconds"])

                # Freeze-frame on arrival: holds the final (arrived) frame
                # -- destination banner + marker already on screen -- for a
                # few extra seconds instead of cutting away the instant the
                # walker reaches the destination, so a viewer actually has
                # time to register where this is.
                #
                # The walker's own halo+dot (drawn on TOP of every static
                # layer each frame) lands exactly on the destination pin at
                # this final frame and is bigger than it, so it completely
                # hides the teardrop underneath -- clearing those two
                # layers first lets the actual pin read clearly in the held
                # frame instead of looking like an oversized blurry circle.
                if not crashed and last_png_bytes is not None:
                    # The countdown ends on 0 and holds there. It used to swap in the leg's own total here ("the
                    # walk you just did"), but under the same label as the countdown it read as the counter
                    # jumping back to the start (2026-11-21).
                    total_m, total_min, total_dist_text = 0.0, 0, "0 m"
                    await page.evaluate(
                        """([distText, minText]) => {
                            if (window.deckgl) {
                                const staticLayers = (window.deckgl.props.layers || [])
                                    .filter(l => !['walker-halo', 'walker-dot'].includes(l.id));
                                window.deckgl.setProps({ layers: staticLayers });
                            }
                            const timeEl = document.getElementById('hud-time');
                            if (timeEl) timeEl.textContent = minText;
                            const distEl = document.getElementById('hud-dist');
                            if (distEl) distEl.textContent = distText;
                        }""",
                        [total_dist_text, hud_minutes.format(n=total_min)],
                    )
                    await _set_hud_card(total_m, total_min, arrived=True)
                    await _wait_for_paint(page)
                    last_png_bytes = await page.screenshot(**_FRAME_SHOT)
                    if ripple_dest and dest_lat is not None and dest_lon is not None:
                        _ring(dest_lon, dest_lat)

                    # Brief hold on this plain arrived frame before the
                    # photo takes over -- without it, the clip cuts straight
                    # from "still walking" to "photo popping in" the instant
                    # the walker stops, with no beat to register arrival.
                    if dest_popup_image:
                        # The arrived map holds for the freeze, then the small
                        # photo card pops up and waits for the rest of the voice
                        # (small_hold_seconds below, shortened by the freeze so
                        # the clip's length doesn't change).
                        pre_popup_hold_frames = int(tuning.RESIDENTIAL_ARRIVAL_FREEZE_SECONDS * fps)
                        for _ in range(pre_popup_hold_frames):
                            await _write_frame(last_png_bytes)

                    # EVERY leg's own destination photo plays here, RIGHT as
                    # the walker arrives (before the plain hold below),
                    # anchoring its leader line to the destination pin's real
                    # on-screen position under the now-locked camera (unlike
                    # at the opening, where the topdown-to-locked transition
                    # is still animating) -- not just leg 0's. cut_after=True:
                    # no fade-out, no outro
                    # afterward -- the clip ends right on the fullscreen
                    # arrival photo, a hard cut instead of fading back to
                    # the map first. Skipped (falls back to a plain hold +
                    # the normal outro) only when this leg's destination has
                    # no popup photo at all.
                    cut_on_arrival = False
                    if dest_popup_image:
                        # Slide the camera so the destination pin lands at a fixed screen spot (centered,
                        # a bit below middle) instead of wherever the whole-leg locked frame left it --
                        # that guarantees the popup card growing above the pin, and the pin's own name
                        # pill below it, always have room, regardless of which way this leg ran.
                        target_px = (
                            tuning.ARRIVAL_RECENTER_TARGET_FRAC[0] * output_size[0],
                            tuning.ARRIVAL_RECENTER_TARGET_FRAC[1] * output_size[1],
                        )
                        new_lon, new_lat = _recenter_view_for_target_px(
                            dest_lon, dest_lat, target_px, locked_lon, locked_lat, locked_zoom, output_size,
                        )
                        pan_frames = max(1, int(tuning.ARRIVAL_RECENTER_SECONDS * fps))
                        for i in range(pan_frames):
                            t = _ease_in_out_cubic((i + 1) / pan_frames)
                            pan_lon = locked_lon + (new_lon - locked_lon) * t
                            pan_lat = locked_lat + (new_lat - locked_lat) * t
                            await page.evaluate(
                                f"""() => {{
                                    if (window.deckgl) {{
                                        window.deckgl.setProps({{
                                            viewState: {{
                                                longitude: {pan_lon}, latitude: {pan_lat},
                                                zoom: {locked_zoom}, pitch: {follow_pitch}, bearing: 0,
                                                transitionDuration: 0
                                            }}
                                        }});
                                    }}
                                }}"""
                            )
                            await _wait_for_paint(page)
                            last_png_bytes = await page.screenshot(**_FRAME_SHOT)
                            await _write_frame(last_png_bytes)
                        locked_lon, locked_lat = new_lon, new_lat

                        arrival_marker_px = _project_lonlat_to_px(
                            dest_lon, dest_lat, locked_lon, locked_lat, locked_zoom,
                            output_size, pitch=follow_pitch,
                        )
                        cut_on_arrival = await _play_leg_photo_card(
                            dest_popup_image, dest_popup_freeze_seconds,
                            "dest_arrival", marker_px=arrival_marker_px, grow=True,
                            cut_after=True, quick=True,
                            small_hold_seconds=_card_hold(
                                None if arrival_wait_seconds is None
                                else max(0.0, arrival_wait_seconds - tuning.RESIDENTIAL_ARRIVAL_FREEZE_SECONDS),
                                dest_popup_narration_seconds,
                            ),
                            pip_end=dest_image_display == "pip",
                            # The camera was just recentered above so the plain "directly above the pin"
                            # spot always has room -- prefer_top keeps it there instead of letting
                            # `_clear_card_spot`'s route-avoidance nudge it off to a side over a few
                            # covered route pixels, while still dodging real HUD chrome if it ever has to.
                            view=(locked_lon, locked_lat, locked_zoom, follow_pitch), prefer_top=True,
                            hold_seconds=(
                                arrival_photo_hold_seconds
                                if arrival_photo_hold_seconds is not None
                                else tuning.RESIDENTIAL_ARRIVAL_POPUP_HOLD_SECONDS
                            ),
                        )
                    else:
                        hold_frames = max(0, int(
                            (arrival_wait_seconds if arrival_wait_seconds is not None
                             else arrival_hold_seconds) * fps
                        ))
                        for _ in range(hold_frames):
                            await _write_frame(last_png_bytes)
                    if end_view_path:
                        # The camera this clip ends on: the next leg opens on it, so the cut can't be seen.
                        write_json_atomic(Path(end_view_path), {
                            "lon": locked_lon, "lat": locked_lat, "zoom": locked_zoom, "pitch": follow_pitch,
                            **({"card": {**end_card, "lonlat": [dest_lon, dest_lat]}} if end_card else {}),
                        })

                    # Outro: the reverse of the intro above -- eases the
                    # locked whole-leg framing back OUT to the same top-down
                    # establishing shot (pitch 0, north-up, zoomed out,
                    # centered exactly on the destination marker) so this
                    # clip ENDS on an overview shot, and the next leg's clip
                    # (see intro block) starts on its own overview shot and
                    # descends back in -- cutting the two together reads as
                    # the camera changing focus to a new stretch of road.
                    # Skipped entirely when the arrival photo just cut the
                    # clip -- there's nothing left to ease back out FROM,
                    # the fullscreen photo was already the last frame.
                    # None either when the next leg carries on from this camera (end_view_path).
                    outro_frames = (
                        0 if cut_on_arrival or end_view_path else max(0, int(topdown_transition_seconds * fps))
                    )
                    if outro_frames > 0:
                        last_row = smooth_df.iloc[-1]
                        for i in range(outro_frames):
                            t = _ease_in_out_cubic((i + 1) / outro_frames)
                            zoom = locked_zoom + (topdown_zoom - locked_zoom) * t
                            pitch = follow_pitch * (1.0 - t)
                            bearing = 0.0
                            lon = locked_lon + (last_row["lon"] - locked_lon) * t
                            lat = locked_lat + (last_row["lat"] - locked_lat) * t
                            js = f"""
                            if (window.deckgl) {{
                                window.deckgl.setProps({{
                                    viewState: {{
                                        longitude: {lon}, latitude: {lat},
                                        zoom: {zoom}, pitch: {pitch}, bearing: {bearing},
                                        transitionDuration: 0
                                    }}
                                }});
                            }}
                            """
                            await page.evaluate(js)
                            await page.wait_for_timeout(50)
                            png_bytes = await page.screenshot(**_FRAME_SHOT)
                            await _write_frame(png_bytes)

                        # Same tile warm-up problem as the intro's, mirrored:
                        # the outro just swept zoom all the way down to
                        # `topdown_zoom` in <2s, so give Mapbox a real beat
                        # to finish loading those low-zoom tiles before the
                        # clip ends on this frame (it's also what the NEXT
                        # leg's own intro warm-up starts from, visually).
                        await page.wait_for_timeout(400)
                        final_topdown_png = await page.screenshot(**_FRAME_SHOT)
                        for _ in range(max(1, int(0.3 * fps))):
                            await _write_frame(final_topdown_png)
            finally:
                await browser.close()
    except BaseException:
        await sink.abort()
        raise
    finally:
        server.shutdown()
        server.server_close()

    await _finalize_clip()
    return produced_paths
