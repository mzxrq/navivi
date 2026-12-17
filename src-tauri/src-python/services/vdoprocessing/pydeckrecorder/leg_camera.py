"""Camera framing and screen projection for the pydeck route pages: fitting a view to a path, the leg
margins kept clear of the HUD, lon/lat -> pixel projection and where a photo card can sit."""

from __future__ import annotations

import math
from typing import List, Tuple

from services import tuning

_R = 6378137.0
_EARTH_CIRCUMFERENCE_M = 2 * math.pi * _R
_TILE_SIZE_PX = 512


def _merc_y(lat: float, scale: float) -> float:
    """Web Mercator y of a latitude, on a world `scale` pixels tall."""
    sin_lat = max(-0.9999, min(0.9999, math.sin(math.radians(lat))))
    return (0.5 - math.log((1.0 + sin_lat) / (1.0 - sin_lat)) / (4.0 * math.pi)) * scale


def _ease_in_out_cubic(t: float) -> float:
    """Standard ease-in-out cubic (0..1 -> 0..1) -- used to shape the
    top-down/chase-cam transitions (see `topdown_transition_seconds` on
    render_residential_leg_pydeck) so they read as a smooth cinematic
    camera move rather than a linear ramp."""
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
    """Center (lon, lat) and Mapbox GL zoom that fits every point of
    `lons`/`lats` inside `output_size`, padded by `padding_frac` on each
    side -- the "locked" camera framing used for a leg's whole walking
    animation (see render_residential_leg_pydeck's locked-camera
    docstring): unlike `follow_zoom` (sized for a close, street-level
    chase-cam), this is sized to keep the ENTIRE leg's path on screen at
    once. `top_margin_px`/`bottom_margin_px` keep taller clear bands (the
    corner banners, the burned-in caption) and center the path between them."""
    lat_min, lat_max = min(lats), max(lats)
    lon_min, lon_max = min(lons), max(lons)
    lat_span = lat_max - lat_min

    if pitch > 0:
        pitch_rad = math.radians(min(pitch, 75.0))
        # A pitched camera shrinks the horizontal field of view at the bottom
        # of the screen due to perspective. We must pad the bounding box
        # proportionately more to keep the bottom corners in frame.
        # cos(pitch) exactly models the horizontal squeeze at the target plane.
        # proportionately more to keep the bottom corners in frame, but scale
        # the effect down so it doesn't zoom out *too* far and make the path tiny.
        padding_frac += ((1.0 / math.cos(pitch_rad)) - 1.0) * 0.4

        # It also shifts the vertical center of the visible ground plane far
        # upwards. We counteract this by pulling the camera's target coordinate
        # south (downwards), so the bounding box remains centered in the
        # trapezoidal visible area instead of clinging to the bottom edge.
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
    # `padding_frac` alone only pads the path's own geographic bounding box
    # by a PERCENTAGE of its span -- fine for a long leg, but the start/dest
    # pins and their name pills take up a FIXED number of screen pixels
    # (the pin extends ~80px above its point, its label pill another ~40px
    # below), so on a short/tight leg a percentage of a small span still
    # isn't enough actual pixels to keep them on screen -- the marker at
    # the bbox edge gets clipped by the frame. Subtracting this fixed pixel
    # margin from the usable width/height (on top of the existing
    # percentage padding) guarantees that much real screen space around the
    # path regardless of how small its own span is.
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
    # Shift the camera so the path sits centered between the two margins
    # (south when the bottom band is taller).
    shift_px = (bottom_margin_px - top_margin_px) / 2.0
    if shift_px:
        meters_per_px = _WEBMERCATOR_EARTH_CIRCUMFERENCE_M * lon_scale / (_WEBMERCATOR_TILE_PX * 2.0 ** zoom)
        center_lat -= shift_px * meters_per_px / meters_per_deg_lat
    return center_lon, center_lat, zoom


def _view_keeping_pin(view, lons, lats, pin, output_size, pitch: float = 0.0, **fit) -> Tuple[float, float, float]:
    """`view` (lon, lat, zoom), unless the `pin` (lon, lat) of a stop outside the stretch would show half cut or
    pressed against the frame's edge: then the view that takes it in with the stretch (`lons`, `lats`)."""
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
    """(lons, lats) of the path rows `lo:hi` plus every stop-by within _FRAME_STOPBY_MAX_M of the
    route whose nearest path row falls in that stretch, so a stop-by seen from the route is inside
    the leg's camera frame too. Not one popped up at a stop ("pops_after"): the camera flies out to it there, and
    keeping it in the walk's frame as well shrank the route."""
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


# Top clearance for a leg's locked framing, measured to a pin's POINT: the corner banners (24px down,
# ~70px tall), a 16px gap, then the 60px pin standing above its point. tuning.LEG_FRAME_TOP_MARGIN_PX.
_LEG_TOP_MARGIN_PX = float(tuning.LEG_FRAME_TOP_MARGIN_PX)


def _leg_bottom_margin_px(bottom_reserve_px: float) -> float:
    """Bottom margin for a leg's locked framing: the caption band plus room
    for the start pin's name pill under its point."""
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
    """Screen pixel a (lon, lat) point projects to under a north-up
    Mapbox GL view centered on (view_lon, view_lat) at `zoom`, with an
    optional camera `pitch` (tilt).
    
    This matches the Web Mercator projection and 3D camera model deck.gl
    uses, allowing a marker's on-screen position to be accurately computed
    in Python (so HTML overlays can be perfectly anchored to it)."""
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
    """The (view_lon, view_lat) that puts (lon, lat) at `target_px` under this same `zoom`, north-up
    (pitch=0) -- the exact inverse of `_project_lonlat_to_px`'s flat-projection branch, used to slide
    the arrival camera so the destination pin lands at a fixed screen spot instead of wherever the
    whole-leg locked frame happened to leave it (so its popup card has guaranteed room above it)."""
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
    """(left, top) of a w x h card beside the marker at (mx, my): first off every on-screen prop in
    `obstacles` (left, top, w, h), then covering the fewest route points, then with the shortest leader.
    Above first (the old spot), then below, right, left, diagonals; the leader grows only when the near spots hit a prop
    or the route.

    `prefer_top`: the caller already made sure there's nothing ELSE in the way up there (e.g. the arrival
    camera recenter below, which exists for exactly this) -- so once the plain "above" spot clears actual
    screen furniture, take it even if the route line runs under it, instead of letting a few covered route
    points bump the card off to a side where it no longer reads as sitting on top of the pin."""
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


def _joined_zoom(fit: float, prev: float) -> float:
    """The zoom of a leg that carries on from the one before: `prev` (a pure slide) while the leg fits at it and is
    not too small (within tuning.LEG_KEEP_ZOOM_SLACK of `fit`), else the leg's own `fit`."""
    return prev if fit - tuning.LEG_KEEP_ZOOM_SLACK <= prev <= fit else fit


def _glide(start, end, frames: int) -> list:
    """(lon, lat, zoom) per frame, eased from `start` to `end`."""
    steps = (_ease_in_out_cubic((i + 1) / frames) for i in range(frames))
    return [tuple(a + (b - a) * t for a, b in zip(start, end)) for t in steps]


def _close_stopby_view(df_raw, row: int, stopbys, camera, output_size, pitch: float, bands):
    """The view that zooms in on the next stop-bys (`stopbys`, in walking order, from path row `row`) when they are
    bunched too close to read at `camera`; None when they are not."""
    best = None
    lons, lats = [], []
    top, bottom = bands
    for lm in stopbys:
        near = int(((df_raw["lat"] - lm["lat"]) ** 2 + (df_raw["lon"] - lm["lon"]) ** 2).to_numpy().argmin())
        part = df_raw.iloc[row:max(near, row) + 1]
        lons += [float(lm["lon"])]
        lats += [float(lm["lat"])]
        lon, lat, zoom = _fit_view_for_path(
            part["lon"].tolist() + lons, part["lat"].tolist() + lats, output_size,
            padding_frac=tuning.LEG_FRAME_PADDING, pitch=pitch, bottom_margin_px=bottom, top_margin_px=top,
        )
        zoom = min(zoom, tuning.LEG_CLOSE_STOPBY_MAX_ZOOM)
        if zoom < camera[2] + tuning.LEG_CLOSE_STOPBY_MIN_GAIN:
            break
        best = (lon, lat, min(zoom, camera[2] + tuning.LEG_CLOSE_STOPBY_MAX_GAIN))
    return best


def _piece_glide(start, fit, frames: int) -> list:
    """The camera's (lon, lat, zoom) per frame from `start` into the next stop-by piece's `fit` framing: a straight
    eased glide, zooming only as far as _joined_zoom needs."""
    return _glide(start, (fit[0], fit[1], _joined_zoom(fit[2], start[2])), frames)
