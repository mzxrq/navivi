"""Camera and fade arithmetic of a leg's opening."""

from __future__ import annotations
from typing import Dict, Optional, Tuple
from services import tuning
from .leg_camera import (
    _LEG_TOP_MARGIN_PX, _leg_bottom_margin_px, _project_lonlat_to_px,
)


def _glide_view(start, end, t: float) -> tuple:
    """The (lon, lat, zoom) a share `t` of the way from view `start` to view `end`. The centre moves in step with
    the map's scale, so a point seen in both stays on screen all the way: moved evenly, it left the frame while the
    camera was still zoomed in."""
    zoom = start[2] + (end[2] - start[2]) * t
    a, b = 2.0 ** -start[2], 2.0 ** -end[2]
    moved = (2.0 ** -zoom - a) / (b - a) if abs(b - a) > 1e-12 else t
    return start[0] + (end[0] - start[0]) * moved, start[1] + (end[1] - start[1]) * moved, zoom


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


def _leg_bands(themed, output_size, bottom_reserve_px: float) -> Tuple[float, float]:
    """(top, bottom) px a leg's camera keeps clear of the route: the HUD's cards, whichever design they are."""
    bands = _LEG_TOP_MARGIN_PX, _leg_bottom_margin_px(bottom_reserve_px)
    return themed.margins(output_size, *bands) if themed else bands


def _off_screen(lon, lat, camera, pitch, output_size, bands) -> bool:
    """Whether the place is outside the part of the frame left to the map under `camera` (lon, lat, zoom)."""
    x, y = _project_lonlat_to_px(lon, lat, *camera, output_size, pitch=pitch)
    w, h = output_size
    top, bottom = bands
    return not (0.08 * w <= x <= 0.92 * w and top <= y <= h - bottom)


def _glide_seconds(from_zoom: float, to_zoom: float) -> float:
    """How long a leg that carries on from the one before takes to move into its own framing."""
    wanted = abs(to_zoom - from_zoom) * tuning.LEG_GLIDE_SECONDS_PER_ZOOM
    return min(tuning.LEG_GLIDE_MAX_SECONDS, max(tuning.LEG_CONTINUE_GLIDE_SECONDS, wanted))


def _intro_frames(prior_trail, opening_view: Optional[Dict], locked_zoom, transition_seconds: float, fps: int) -> int:
    """The opening's pull-in, in frames. It opens on a true top-down shot (pitch 0, north-up, zoomed out, centred on
    the walker's start marker) and eases into the locked whole-leg framing before the walker starts moving; the
    camera then STAYS there for the whole walk. A leg that carries on from the one before glides instead."""
    seconds = (
        _glide_seconds(float(opening_view["zoom"]), locked_zoom)
        if prior_trail and opening_view else transition_seconds
    )
    return max(0, int(seconds * fps))


def _topdown_zoom(locked_zoom, follow_zoom: float, delta: float) -> float:
    """The establishing shot's zoom, floored well above a country/region scale: locked_zoom is a per-leg
    fit-to-path zoom (often much lower than the old fixed follow_zoom=19 the delta was tuned against), so
    subtracting the full delta unclamped could push a short leg's shot out to a whole-Japan view."""
    zoom = locked_zoom if locked_zoom is not None else follow_zoom
    return max(zoom - delta, zoom - 1.5, 13.5)
