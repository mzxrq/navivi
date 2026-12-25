# Notes: .agents/pymap/services/mapfetcher/mapgeometry.md
# [I/O] Import libraries for map fetching and geometry processing
from typing import Any, Final, NamedTuple, Optional, Tuple, List, Dict
import numpy as np
import pandas as pd
import math

# [I/O] Import service dependencies for Integration
from services import tuning
from services.logger.logger import setup_logger

# A waypoint farther than this (degrees, ~50 m) from the track is off it (build_waypoint_index).
_OFF_ROUTE_DEGREES = 0.0005

# [Utility] Log setup for debugging and monitoring
logger = setup_logger("MapEngine")

EARTH_RADIUS_METERS: Final[float] = 6378137.0
NOISE_FILTER_DISTANCE: Final[float] = 0.1

# --- Web Mercator view math -----------------------------------------------
_EARTH_CIRCUMFERENCE_M: Final[float] = 2 * math.pi * EARTH_RADIUS_METERS
_TILE_SIZE_PX: Final[int] = 512


def _mercator_x(lon: float) -> float:
    return lon * (EARTH_RADIUS_METERS * math.pi / 180.0)


def _mercator_y(lat: float) -> float:
    return EARTH_RADIUS_METERS * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def _inverse_mercator_y(my: float) -> float:
    return math.degrees(2 * math.atan(math.exp(my / EARTH_RADIUS_METERS)) - math.pi / 2)


def meters_per_pixel_for_extent(extent: Tuple[float, float, float, float], img_w: int) -> float:
    min_x, max_x, min_y, max_y = extent
    if img_w <= 0 or max_x <= min_x:
        return 0.0
    lat_mid = _inverse_mercator_y((min_y + max_y) / 2.0)
    return (max_x - min_x) / img_w * math.cos(math.radians(lat_mid))


def meters_per_pixel(zoom: float) -> float:
    """Ground meters covered by one screen pixel at a given zoom level."""
    return _EARTH_CIRCUMFERENCE_M / (_TILE_SIZE_PX * (2.0 ** zoom))


def zoom_for_ground_width(width_m: float, width_px: int) -> float:
    return math.log2(_EARTH_CIRCUMFERENCE_M * width_px / (_TILE_SIZE_PX * max(1.0, width_m)))


def extent_for_view(
    center_lon: float, center_lat: float, zoom: float, output_size: Tuple[int, int]
) -> Tuple[float, float, float, float]:
    out_w, out_h = output_size
    mpp = meters_per_pixel(zoom)
    cx, cy = _mercator_x(center_lon), _mercator_y(center_lat)
    return (
        cx - (out_w / 2.0) * mpp, cx + (out_w / 2.0) * mpp,
        cy - (out_h / 2.0) * mpp, cy + (out_h / 2.0) * mpp,
    )


# --- Framing a close-up so the route through it stays visible -------------

_FOCUS_MARGIN_FRAC = 0.08
_FOCUS_ZOOM_STEP = 0.1
_FOCUS_CENTER_GRID = 7
_FOCUS_VISIBLE_RATIO = 0.3
_FOCUS_SAMPLES = 400
_FOCUS_BIAS_TOLERANCE = 0.92
_FOCUS_VERTICAL_BIAS_FRAC = -0.30


def _resample_local_route(
    route_latlon, target_mx: float, target_my: float, radius_m: float
):
    pts = [(_mercator_x(lon), _mercator_y(lat)) for lat, lon in (route_latlon or [])]
    if len(pts) < 2:
        return None

    arr = np.asarray(pts, dtype=float)
    d2 = (arr[:, 0] - target_mx) ** 2 + (arr[:, 1] - target_my) ** 2
    nearest = int(np.argmin(d2))

    seg = np.hypot(np.diff(arr[:, 0]), np.diff(arr[:, 1]))
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    along = cum - cum[nearest]
    keep = np.abs(along) <= radius_m
    if keep.sum() < 2:
        keep[max(0, nearest - 1): nearest + 2] = True
    local = arr[keep]
    if len(local) < 2:
        return None

    local_seg = np.hypot(np.diff(local[:, 0]), np.diff(local[:, 1]))
    local_cum = np.concatenate([[0.0], np.cumsum(local_seg)])
    total = float(local_cum[-1])
    if total <= 0:
        return None

    n = _FOCUS_SAMPLES
    want = np.linspace(0.0, total, n)
    sx = np.interp(want, local_cum, local[:, 0])
    sy = np.interp(want, local_cum, local[:, 1])
    samples = np.column_stack([sx, sy])

    sd2 = (sx - target_mx) ** 2 + (sy - target_my) ** 2
    return samples, total / (n - 1), int(np.argmin(sd2))


def _visible_run_length(
    samples, spacing: float, target_index: int,
    cx: float, cy: float, half_w: float, half_h: float,
) -> float:
    inside = (
        (np.abs(samples[:, 0] - cx) <= half_w)
        & (np.abs(samples[:, 1] - cy) <= half_h)
    )
    if not inside[target_index]:
        return 0.0
    n = len(inside)
    lo = target_index
    while lo > 0 and inside[lo - 1]:
        lo -= 1
    hi = target_index
    while hi < n - 1 and inside[hi + 1]:
        hi += 1
    return (hi - lo) * spacing


class _FocusFrame(NamedTuple):
    """Output size and the target's Mercator position."""
    out_w: int
    out_h: int
    tx: float
    ty: float


class _FocusSearch(NamedTuple):
    """Everything `_focus_best_at` needs: the local route, the optional bias point, the extra points to fit."""
    frame: _FocusFrame
    samples: Any
    spacing: float
    target_index: int
    bias: Optional[Tuple[float, float]]
    must_fit_m: Optional[np.ndarray]


def _focus_view_at(cx: float, cy: float, zoom: float):
    return (cx / (EARTH_RADIUS_METERS * math.pi / 180.0), _inverse_mercator_y(cy), zoom)


def _focus_with_vertical_bias(frame: _FocusFrame, cx: float, cy: float, zoom: float):
    mpp = _EARTH_CIRCUMFERENCE_M / (_TILE_SIZE_PX * (2.0 ** zoom))
    half_h = (frame.out_h / 2.0) * mpp * (1.0 - 2.0 * _FOCUS_MARGIN_FRAC)
    cy = cy + _FOCUS_VERTICAL_BIAS_FRAC * half_h
    cy = min(frame.ty + half_h, max(frame.ty - half_h, cy))
    return _focus_view_at(cx, cy, zoom)


def _focus_bias_point(frame: _FocusFrame, next_lat: Optional[float], next_lon: Optional[float]):
    if next_lat is None or next_lon is None:
        return None
    nx, ny = _mercator_x(next_lon), _mercator_y(next_lat)
    return (frame.tx + nx) / 2.0, (frame.ty + ny) / 2.0


def _focus_must_fit_mercator(must_fit_latlon):
    if not must_fit_latlon:
        return None
    return np.asarray(
        [(_mercator_x(lon), _mercator_y(lat)) for lat, lon in must_fit_latlon],
        dtype=float,
    )


def _focus_scan_candidates(search: _FocusSearch, half_w: float, half_h: float):
    """Scores every grid centre: ([(length, cx, cy, fit_count)], best_length)."""
    frame, must_fit_m = search.frame, search.must_fit_m
    candidates = []
    best_length = 0.0
    for cx in np.linspace(frame.tx - half_w, frame.tx + half_w, _FOCUS_CENTER_GRID):
        for cy in np.linspace(frame.ty - half_h, frame.ty + half_h, _FOCUS_CENTER_GRID):
            length = _visible_run_length(
                search.samples, search.spacing, search.target_index, cx, cy, half_w, half_h
            )
            fit_count = 0
            if must_fit_m is not None and len(must_fit_m):
                fit_count = int(np.count_nonzero(
                    (np.abs(must_fit_m[:, 0] - cx) <= half_w)
                    & (np.abs(must_fit_m[:, 1] - cy) <= half_h)
                ))
            candidates.append((length, cx, cy, fit_count))
            best_length = max(best_length, length)
    return candidates, best_length


def _focus_best_at(search: _FocusSearch, zoom: float):
    """(length, cx, cy) of the best centre at one zoom level."""
    frame = search.frame
    mpp = _EARTH_CIRCUMFERENCE_M / (_TILE_SIZE_PX * (2.0 ** zoom))
    half_w = (frame.out_w / 2.0) * mpp * (1.0 - 2.0 * _FOCUS_MARGIN_FRAC)
    half_h = (frame.out_h / 2.0) * mpp * (1.0 - 2.0 * _FOCUS_MARGIN_FRAC)
    candidates, best_length = _focus_scan_candidates(search, half_w, half_h)
    if best_length <= 0:
        return (0.0, frame.tx, frame.ty)
    if search.bias is None:
        best = max(candidates, key=lambda c: (c[3], c[0]))
        return best[0], best[1], best[2]
    bias_mx, bias_my = search.bias
    threshold = best_length * _FOCUS_BIAS_TOLERANCE
    near_best = [c for c in candidates if c[0] >= threshold]
    max_fit = max(c[3] for c in near_best)
    near_best = [c for c in near_best if c[3] == max_fit]
    best = min(near_best, key=lambda c: (c[1] - bias_mx) ** 2 + (c[2] - bias_my) ** 2)
    return best[0], best[1], best[2]


def choose_route_focus_view(
    route_latlon,
    target_lat: float,
    target_lon: float,
    output_size: Tuple[int, int],
    min_zoom: float,
    max_zoom: float,
    next_lat: Optional[float] = None,
    next_lon: Optional[float] = None,
    must_fit_latlon: Optional[List[Tuple[float, float]]] = None,
) -> Tuple[float, float, float]:
    out_w, out_h = output_size
    tx, ty = _mercator_x(target_lon), _mercator_y(target_lat)
    frame = _FocusFrame(out_w, out_h, tx, ty)

    if max_zoom < min_zoom:
        min_zoom, max_zoom = max_zoom, min_zoom
    widest_mpp = _EARTH_CIRCUMFERENCE_M / (_TILE_SIZE_PX * (2.0 ** min_zoom))
    radius_m = math.hypot(out_w, out_h) * widest_mpp

    local = _resample_local_route(route_latlon, tx, ty, radius_m)
    if local is None:
        return _focus_with_vertical_bias(frame, tx, ty, max_zoom)
    samples, spacing, target_index = local

    search = _FocusSearch(
        frame, samples, spacing, target_index,
        _focus_bias_point(frame, next_lat, next_lon),
        _focus_must_fit_mercator(must_fit_latlon),
    )

    reference = _focus_best_at(search, min_zoom)[0]
    if reference <= 0:
        return _focus_with_vertical_bias(frame, tx, ty, max_zoom)
    wanted = reference * _FOCUS_VISIBLE_RATIO

    zoom = max_zoom
    fallback = None
    while zoom >= min_zoom - 1e-9:
        length, cx, cy = _focus_best_at(search, zoom)
        if fallback is None or length > fallback[0]:
            fallback = (length, cx, cy, zoom)
        if length >= wanted:
            return _focus_with_vertical_bias(frame, cx, cy, zoom)
        zoom -= _FOCUS_ZOOM_STEP

    _, cx, cy, zoom = fallback
    return _focus_with_vertical_bias(frame, cx, cy, zoom)


def bbox_for_view(
    center_lon: float, center_lat: float, zoom: float, output_size: Tuple[int, int]
) -> Dict[str, float]:
    min_x, max_x, min_y, max_y = extent_for_view(
        center_lon, center_lat, zoom, output_size
    )
    deg = EARTH_RADIUS_METERS * math.pi / 180.0
    return {
        "min_lat": _inverse_mercator_y(min_y),
        "max_lat": _inverse_mercator_y(max_y),
        "min_lon": min_x / deg,
        "max_lon": max_x / deg,
    }

# [Map] Map routing geometry smoothing and time pacing parameters
class RouteGeometryProcessor:
    """Processes route geometry for smoothing and time pacing."""

    # [Utility] Get bounding box for a set of lat/lon points
    @staticmethod
    def get_bounding_box(route_df : pd.DataFrame, padding_factor : float = 0.15, **kwargs) -> Dict[str, float]:
        """Calculate the bounding box with optional padding."""

        min_lat, max_lat = route_df["latitude"].min(), route_df["latitude"].max()
        min_lon, max_lon = route_df["longitude"].min(), route_df["longitude"].max()

        lat_padding = (max_lat - min_lat) * padding_factor
        lon_padding = (max_lon - min_lon) * padding_factor

        return {
            "min_lat": min_lat - lat_padding,
            "max_lat": max_lat + lat_padding,
            "min_lon": min_lon - lon_padding,
            "max_lon": max_lon + lon_padding,
        }

    # [Map] Find the nearest route_df row index for each waypoint (nearest-neighbor match)
    @staticmethod
    def build_waypoint_index(
        route_df: pd.DataFrame, waypoints: List[Dict]
    ) -> List[int]:
        if route_df.empty or not waypoints:
            return []
        coords = route_df[["latitude", "longitude"]].to_numpy()
        num_points = len(coords)
        indices: List[int] = []
        search_start = 0
        for n, wp in enumerate(waypoints):
            lat, lng = wp["lat"], wp.get("lng", wp.get("lon"))
            window = coords[search_start:]
            if len(window) == 0:
                indices.append(num_points - 1)
                continue
            dist = np.sqrt((window[:, 0] - lat) ** 2 + (window[:, 1] - lng) ** 2)
            if dist.min() > _OFF_ROUTE_DEGREES:
                indices.append(search_start)
                continue
            first = int(np.flatnonzero(dist <= dist.min() + tuning.LOOP_ROUTE_MATCH_DEGREES)[0])
            # The pass ends only well clear of the spot: a street just short of it is still the way there.
            away = np.flatnonzero(dist[first:] > dist.min() + 2 * tuning.LOOP_ROUTE_MATCH_DEGREES)
            end = first + int(away[0]) if away.size else len(dist)
            local_idx = first + int(np.argmin(dist[first:end]))  # the closest point of that first pass
            if n == len(waypoints) - 1:
                local_idx = int(np.argmin(dist))  # the trip ends at the final stop: its closest point, not an earlier pass
            global_idx = search_start + local_idx
            indices.append(global_idx)
            search_start = global_idx

        for i in range(1, len(indices)):
            if indices[i] <= indices[i - 1]:
                indices[i] = min(num_points - 1, indices[i - 1] + 1)
        tail = coords[indices[-1]:]
        if len(tail) > 1 and not waypoints[-1].get("isStopBy"):
            step = np.diff(tail, axis=0) * [111_320.0, 111_320.0 * np.cos(np.radians(tail[0, 0]))]
            if np.hypot(step[:, 0], step[:, 1]).sum() <= tuning.LAST_STOP_TAIL_METERS:
                indices[-1] = num_points - 1
        return indices

    # [Map] Douglas-Peucker algorithm for path simplification
    @staticmethod
    def douglas_peucker(points: List[Tuple[float, float]], tolerance: float, **kwargs) -> List[int]:
        if len(points) < 3:
            return list(range(len(points)))

        pts = np.array(points)
        keep = {0, len(points) - 1}

        # [NOTE] [Map] Recursively keeps only the point farthest from the start-end chord when it exceeds tolerance, discarding the rest of the segment as redundant.
        def _dp(start, end):
            if end - start <= 1:
                return
            line = pts[end] - pts[start]
            line_len = np.hypot(*line)
            if line_len == 0:
                dists = np.hypot(*(pts[start + 1 : end] - pts[start]).T)
            else:
                norm = np.array([-line[1], line[0]]) / line_len
                dists = np.abs((pts[start + 1 : end] - pts[start]) @ norm)

            max_idx = np.argmax(dists)
            max_dist = dists[max_idx]
            mid = start + 1 + max_idx

            if max_dist > tolerance:
                keep.add(mid)
                _dp(start, mid)
                _dp(mid, end)

        _dp(0, len(points) - 1)
        return sorted(keep)

    # [Map] Easing function for smooth animations
    @staticmethod
    def ease_in_out_cubic(t: np.ndarray) -> np.ndarray:
        return np.where(t < 0.5, 4 * t**3, 1 - ((-2 * t + 2) ** 3) / 2)

    # [Map] Make a cubic B-spline interpolation for smooth path generation
    @staticmethod
    def make_cubic_b_spline(t: np.ndarray, values: np.ndarray, k: int = 3) -> np.ndarray:
        from scipy.interpolate import make_interp_spline  # half a second to load, for every part made

        return make_interp_spline(t, values, k=k)

    # [Map] Generate an animated path between waypoints
    @staticmethod
    def get_smooth_path(
        points: List[Tuple[float, float]],
        num_frames: int,
        simplify_tolerance_px: float = 3.0,
        ease: bool = True,
        curve: bool = False,
        **kwargs,
    ) -> np.ndarray:

        filtered_pts = [points[0]]
        for p in points[1:]:
            if np.hypot(p[0] - filtered_pts[-1][0], p[1] - filtered_pts[-1][1]) > NOISE_FILTER_DISTANCE:
                filtered_pts.append(p)

        if len(filtered_pts) > 2:
            keep_idx = RouteGeometryProcessor.douglas_peucker(
                filtered_pts, tolerance=simplify_tolerance_px
            )
            filtered_pts = [filtered_pts[i] for i in keep_idx]

        pts = np.array(filtered_pts, dtype=float)
        n = len(pts)
        if n < 2:
            if len(points) > 0:
                return np.array([points[0]] * num_frames)
            return np.zeros((num_frames, 2))

        diffs = np.diff(pts, axis=0)
        dists = np.hypot(diffs[:, 0], diffs[:, 1])
        cum_dists = np.concatenate(([0], np.cumsum(dists)))

        total_dist = cum_dists[-1]
        t = cum_dists / total_dist if total_dist > 0 else np.linspace(0, 1, n)
        t_linear = np.linspace(0, 1, num_frames)
        t_fine = RouteGeometryProcessor.ease_in_out_cubic(t_linear) if ease else t_linear

        if curve:
            k = min(3, n - 1)
            sx = RouteGeometryProcessor.make_cubic_b_spline(t, pts[:, 0], k=k)
            sy = RouteGeometryProcessor.make_cubic_b_spline(t, pts[:, 1], k=k)
            return np.vstack([sx(t_fine), sy(t_fine)]).T

        x = np.interp(t_fine, t, pts[:, 0])
        y = np.interp(t_fine, t, pts[:, 1])
        return np.vstack([x, y]).T

    # [Map] Project a single lat/lon coordinate to pixel coordinates based on map extent and image size
    @staticmethod
    def project_latlon_to_pixel(lat: float, lon: float,extent: Tuple[float, float, float, float],img_w: int,img_h: int) -> List[float]:

        min_x, max_x, min_y, max_y = extent
        r = EARTH_RADIUS_METERS
        mx = lon * (r * np.pi / 180.0)
        my = np.log(np.tan((90.0 + lat) * np.pi / 360.0)) * r
        px = (mx - min_x) / (max_x - min_x) * img_w
        py = (max_y - my) / (max_y - min_y) * img_h

        return [float(px), float(py)]

    @staticmethod
    def pixel_to_latlon(px: float, py: float, extent: Tuple[float, float, float, float], img_w: int, img_h: int) -> List[float]:
        min_x, max_x, min_y, max_y = extent
        r = EARTH_RADIUS_METERS
        mx = min_x + (px / img_w) * (max_x - min_x)
        my = max_y - (py / img_h) * (max_y - min_y)
        lon = mx / (r * np.pi / 180.0)
        lat = (2 * np.arctan(np.exp(my / r)) - np.pi / 2) * (180.0 / np.pi)
        return [float(lat), float(lon)]

    # [NOTE] [Map] Projects point P onto segment AB, clamping t to [0, 1] so the closest point stays within the segment's endpoints rather than the infinite line through them.
    @staticmethod
    def point_to_segment_distance(
        px: float, py: float, ax: float, ay: float, bx: float, by: float
    ) -> float:
        abx, aby = bx - ax, by - ay
        seg_len_sq = abx * abx + aby * aby
        if seg_len_sq < 1e-9:
            return float(np.hypot(px - ax, py - ay))
        t = max(0.0, min(1.0, ((px - ax) * abx + (py - ay) * aby) / seg_len_sq))
        closest_x, closest_y = ax + t * abx, ay + t * aby
        return float(np.hypot(px - closest_x, py - closest_y))

    @staticmethod
    def is_real_label(label: Any) -> bool:
        if label is None:
            return False
        if isinstance(label, float) and math.isnan(label):
            return False
        return str(label).strip() != ""