# Notes: .agents/pymap/services/vdoprocessing/pydeckrecorder/leg_camera.md

from __future__ import annotations

import math
from typing import List, Tuple

import numpy as np

from services import tuning
from .pin_icons import NAME_PX

_R = 6378137.0
_EARTH_CIRCUMFERENCE_M = 2 * math.pi * _R
_TILE_SIZE_PX = 512


def _merc_y(lat: float, scale: float) -> float:
    """Web Mercator y of a latitude, on a world `scale` pixels tall."""
    sin_lat = max(-0.9999, min(0.9999, math.sin(math.radians(lat))))
    return (0.5 - math.log((1.0 + sin_lat) / (1.0 - sin_lat)) / (4.0 * math.pi)) * scale


def _ease_in_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 4 * t * t * t if t < 0.5 else 1 - pow(-2 * t + 2, 3) / 2


_WEBMERCATOR_EARTH_CIRCUMFERENCE_M = 2 * math.pi * 6378137.0
_WEBMERCATOR_TILE_PX = 512  # deck.gl/Mapbox GL's own zoom convention (world = 512 * 2**zoom px)


def _fit_view_for_path(
    lons: List[float], lats: List[float],
    output_size: Tuple[int, int],
    padding_frac: float = 0.05,
    pitch: float = 0.0,
    bottom_margin_px: float = 100.0,
    top_margin_px: float = 100.0,
) -> Tuple[float, float, float]:
    lat_min, lat_max = min(lats), max(lats)
    lon_min, lon_max = min(lons), max(lons)
    lat_span = lat_max - lat_min

    if pitch > 0:
        pitch_rad = math.radians(min(pitch, 75.0))
        padding_frac += ((1.0 / math.cos(pitch_rad)) - 1.0) * 0.4

        lat_shift_frac = math.sin(pitch_rad) * 0.2
        lat_min -= lat_span * lat_shift_frac
        lat_max -= lat_span * lat_shift_frac

    center_lat = (lat_min + lat_max) / 2.0
    center_lon = (lon_min + lon_max) / 2.0

    lon_scale = math.cos(math.radians(center_lat))
    meters_per_deg_lat = 111_320.0
    meters_per_deg_lon = 111_320.0 * lon_scale
    lat_span_m = max((lat_max - lat_min) * meters_per_deg_lat, 1.0)
    lon_span_m = max((lon_max - lon_min) * meters_per_deg_lon, 1.0)

    out_w, out_h = output_size
    _marker_margin_px = float(tuning.LEG_FRAME_SIDE_MARGIN_PX)
    bottom_margin_px = max(_marker_margin_px, bottom_margin_px)
    top_margin_px = max(_marker_margin_px, top_margin_px)
    usable_h = max(1.0, out_h - top_margin_px - bottom_margin_px)
    usable_w = max(1.0, out_w - 2.0 * _marker_margin_px)
    pad = 1.0 + padding_frac
    # Web Mercator stretches north-south by 1/cos(lat), same as east-west.
    zoom_for_lat = math.log2(
        _WEBMERCATOR_EARTH_CIRCUMFERENCE_M * lon_scale * usable_h / (_WEBMERCATOR_TILE_PX * lat_span_m * pad)
    )
    zoom_for_lon = math.log2(
        _WEBMERCATOR_EARTH_CIRCUMFERENCE_M * lon_scale * usable_w / (_WEBMERCATOR_TILE_PX * lon_span_m * pad)
    )
    zoom = min(zoom_for_lat, zoom_for_lon)
    shift_px = (bottom_margin_px - top_margin_px) / 2.0
    if shift_px:
        meters_per_px = _WEBMERCATOR_EARTH_CIRCUMFERENCE_M * lon_scale / (_WEBMERCATOR_TILE_PX * 2.0 ** zoom)
        center_lat -= shift_px * meters_per_px / meters_per_deg_lat
    return center_lon, center_lat, zoom


def _view_keeping_pin(view, lons, lats, pin, output_size, pitch: float = 0.0, **fit) -> Tuple[float, float, float]:
    x, y = _project_lonlat_to_px(*pin, *view, output_size, pitch=pitch)
    w, h = output_size
    k = h / 1080.0  # a pin is 60 wide and stands 60 above its point, at 1080 lines
    seen = -30 * k < x < w + 30 * k and 0 < y < h + 60 * k
    if not seen or (60 * k <= x <= w - 60 * k and 120 * k <= y <= h - 60 * k):
        return view
    lon, lat, zoom = _fit_view_for_path([*lons, pin[0]], [*lats, pin[1]], output_size, pitch=pitch, **fit)
    return lon, lat, min(zoom, view[2])


# A stop-by farther than this from the route is left out of the camera frame: fitting it would shrink the walk.
_FRAME_STOPBY_MAX_M = 500.0


def _framed_points(df_raw, lo: int, hi: int, landmarks) -> Tuple[List[float], List[float]]:
    part = df_raw.iloc[lo:hi]
    lons, lats = part["lon"].tolist(), part["lat"].tolist()
    for lm in (landmarks or []):
        lat, lon = lm.get("lat"), lm.get("lon")
        if lat is None or lon is None or lm.get("pops_after") is not None:
            continue
        dlat = (df_raw["lat"] - lat) * 111_320.0
        dlon = (df_raw["lon"] - lon) * 111_320.0 * math.cos(math.radians(lat))
        gap = (dlat ** 2 + dlon ** 2).to_numpy()
        nearest = int(gap.argmin())
        if lo <= nearest < hi and gap[nearest] <= _FRAME_STOPBY_MAX_M ** 2:
            lons.append(float(lon))
            lats.append(float(lat))
    return lons, lats


_LEG_TOP_MARGIN_PX = float(tuning.LEG_FRAME_TOP_MARGIN_PX)


def _leg_bottom_margin_px(bottom_reserve_px: float) -> float:
    return max(
        float(tuning.LEG_FRAME_SIDE_MARGIN_PX),
        float(bottom_reserve_px or 0.0) + float(tuning.LEG_FRAME_BOTTOM_PIN_PX),
    )


def _project_lonlat_to_px(
    lon: float, lat: float,
    view_lon: float, view_lat: float, zoom: float,
    output_size: Tuple[int, int],
    pitch: float = 0.0,
) -> Tuple[float, float]:
    scale = _WEBMERCATOR_TILE_PX * (2.0 ** zoom)

    def merc_x(lon_: float) -> float:
        return (lon_ + 180.0) / 360.0 * scale

    out_w, out_h = output_size
    center_x, center_y = merc_x(view_lon), _merc_y(view_lat, scale)
    
    # World point relative to target
    dx = merc_x(lon) - center_x
    dy = center_y - _merc_y(lat, scale)  # Mapbox world Y is positive North (up)

    if pitch > 0:
        # Camera distance to target (deck.gl default altitude is 1.5 viewport heights)
        d = 1.5 * out_h
        pitch_rad = math.radians(pitch)
        sin_p = math.sin(pitch_rad)
        cos_p = math.cos(pitch_rad)
        
        # 3D projection mapping
        depth = d + dy * sin_p
        if depth <= 0:
            depth = 0.0001  # Prevent division by zero behind camera
            
        px = out_w / 2.0 + (dx * d / depth)
        py = out_h / 2.0 - (dy * cos_p * d / depth)
    else:
        px = out_w / 2.0 + dx
        py = out_h / 2.0 - dy

    return px, py


def _recenter_view_for_target_px(
    lon: float, lat: float, target_px: Tuple[float, float],
    view_lon: float, view_lat: float, zoom: float,
    output_size: Tuple[int, int],
) -> Tuple[float, float]:
    scale = _WEBMERCATOR_TILE_PX * (2.0 ** zoom)

    def merc_x(lon_: float) -> float:
        return (lon_ + 180.0) / 360.0 * scale

    out_w, out_h = output_size
    target_x, target_y = target_px

    view_merc_x = merc_x(lon) - target_x + out_w / 2.0
    new_view_lon = view_merc_x / scale * 360.0 - 180.0

    view_merc_y = out_h / 2.0 + _merc_y(lat, scale) - target_y
    y_frac = view_merc_y / scale
    sin_lat = max(-0.9999, min(0.9999, math.tanh(math.pi * (1.0 - 2.0 * y_frac))))
    new_view_lat = math.degrees(math.asin(sin_lat))

    return new_view_lon, new_view_lat


def _clear_card_spot(
    route_px, mx, my, w, h, gap, margin, out_w, out_h, obstacles=(), prefer_top: bool = False,
) -> Tuple[float, float]:
    pad = 10.0  # the route line's own width
    spots = [
        (ring, s)
        for ring, g in enumerate((gap, gap * 3, gap * 6, gap * 10))
        for s in (
            (mx - w / 2, my - g - h), (mx - w / 2, my + g), (mx + g, my - h / 2), (mx - g - w, my - h / 2),
            (mx + g, my - g - h), (mx - g - w, my - g - h), (mx + g, my + g), (mx - g - w, my + g),
        )
    ]

    def clamp(left, top):
        return min(max(left, margin), out_w - w - margin), min(max(top, margin), out_h - h - margin)

    def hidden(left, top):
        return sum(
            max(0.0, min(left + w, ol + ow) - max(left, ol)) * max(0.0, min(top + h, ot + oh) - max(top, ot))
            for ol, ot, ow, oh in obstacles
        )

    def covered(left, top):
        return sum(left - pad <= x <= left + w + pad and top - pad <= y <= top + h + pad for x, y in route_px)

    placed = [(ring, clamp(*s)) for ring, s in spots]
    if prefer_top:
        top_spot = placed[0][1]  # ring 0's first spot is always the plain "above" position
        if hidden(*top_spot) == 0:
            return top_spot
    return min(placed, key=lambda p: (hidden(*p[1]), covered(*p[1]), p[0]))[1]


def _open_spot(route_px, boxes, w, h, margin, out_w, out_h) -> Tuple[float, float]:
    """(left, top) nearest the middle of the frame where a w x h card covers no box (x, y, w, h) and none of the route."""
    gap, step = 14.0, 12.0
    lefts, tops = np.meshgrid(np.arange(margin, out_w - w - margin + 1, step), np.arange(margin, out_h - h - margin + 1, step))
    hidden, covered = np.zeros(lefts.shape), np.zeros(lefts.shape)
    for x, y, bw, bh in boxes:
        hidden += (np.clip(np.minimum(lefts + w + gap, x + bw) - np.maximum(lefts - gap, x), 0, None)
                   * np.clip(np.minimum(tops + h + gap, y + bh) - np.maximum(tops - gap, y), 0, None))
    for x, y in route_px:
        covered += (lefts - gap <= x) & (x <= lefts + w + gap) & (tops - gap <= y) & (y <= tops + h + gap)
    away = np.hypot(lefts + w / 2 - out_w / 2, tops + h / 2 - out_h / 2)
    best = np.lexsort((away.ravel(), covered.ravel(), hidden.ravel()))[0]
    return float(lefts.ravel()[best]), float(tops.ravel()[best])


_PIN_BOX_HALF_W = 180.0  # a place name pill is at most about this wide on each side of its pin


def _pin_boxes(start_xy, end_xy):
    """Where the two end pins and their name pills are drawn: the start's pill under its point, the end's above its pin."""
    (sx, sy), (ex, ey) = start_xy, end_xy
    return (sx - _PIN_BOX_HALF_W, sy - 60, sx + _PIN_BOX_HALF_W, sy + 16 + NAME_PX), (ex - _PIN_BOX_HALF_W, ey - 76 - NAME_PX, ex + _PIN_BOX_HALF_W, ey)


def _clear_of(boxes, cards, gap: float = 10.0) -> bool:
    return not any(
        a[0] < c[2] + gap and c[0] - gap < a[2] and a[1] < c[3] + gap and c[1] - gap < a[3]
        for a in boxes for c in cards
    )


def _fit_clear_of_cards(view, lons, lats, start, end, cards, output_size, bands, step_px: float = 25.0, reach_px: float = 600.0):
    """`view` moved and widened as little as it can be so both end pins and their name pills stay out of the HUD `cards` (video px
    boxes) and the route inside the safe frame; None when `view` already does, or nothing near it does. Flat (pitch 0) views only."""
    w, h = output_size
    top, bottom = bands
    side = float(tuning.LEG_FRAME_SIDE_MARGIN_PX)

    def seen(v, dx=0.0, dy=0.0):
        pts = [_project_lonlat_to_px(lo, la, *v, output_size) for lo, la in
               ((min(lons), min(lats)), (max(lons), max(lats)), (min(lons), max(lats)), (max(lons), min(lats)))]
        xs, ys = [p[0] + dx for p in pts], [p[1] + dy for p in pts]
        ends = [tuple(c + d for c, d in zip(_project_lonlat_to_px(*pt, *v, output_size), (dx, dy))) for pt in (start, end)]
        pins = _pin_boxes(*ends)
        inside = min(xs) >= side and max(xs) <= w - side and min(ys) >= top and max(ys) <= h - bottom
        return inside and all(b[0] >= 20 and b[2] <= w - 20 and b[1] >= 20 and b[3] <= h - 20 for b in pins) and _clear_of(pins, cards)

    if seen(view):
        return None
    lon, lat, zoom = view
    n = int(reach_px // step_px)
    # Down to a level wider, 0.05 at a time; each such step weighs as much as one step off the middle.
    tries = sorted(((k, dx * step_px, dy * step_px) for k in range(21) for dx in range(-n, n + 1) for dy in range(-n, n + 1)),
                   key=lambda o: abs(o[1]) + abs(o[2]) + o[0] * step_px)
    for k, dx, dy in tries:
        z = zoom - 0.05 * k
        if seen((lon, lat, z), dx, dy):
            mpp = _WEBMERCATOR_EARTH_CIRCUMFERENCE_M * math.cos(math.radians(lat)) / (_WEBMERCATOR_TILE_PX * 2.0 ** z)
            moved = (lon - dx * mpp / (111_320.0 * math.cos(math.radians(lat))), lat + dy * mpp / 111_320.0, z)
            if seen(moved):  # the inverse above is flat-earth: keep it only if it holds on the real projection
                return moved
    return None


def _joined_zoom(fit: float, prev: float) -> float:
    return prev if fit - tuning.LEG_KEEP_ZOOM_SLACK <= prev <= fit else fit


def _piece_glide(start, fit, frames: int) -> list:
    end = (fit[0], fit[1], _joined_zoom(fit[2], start[2]))
    steps = (_ease_in_out_cubic((i + 1) / frames) for i in range(frames))
    return [tuple(a + (b - a) * t for a, b in zip(start, end)) for t in steps]
