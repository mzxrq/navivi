# Notes: .agents/pymap/services/vdoprocessing/spatial_renderer/overview_pacing.md

import math
from typing import Dict, List, Optional, Tuple

import numpy as np

from services.mapfetcher.mapfetcher import MapFetcher


def build_mode_breakpoints(points: List, point_modes: List[str]) -> List[Tuple[float, str]]:
    if not points or not point_modes:
        return []
    if len(points) != len(point_modes):
        n = len(points)
        m = len(point_modes)
        point_modes = [point_modes[min(m - 1, int(i * m / n))] for i in range(n)]

    cum = [0.0]
    for i in range(1, len(points)):
        cum.append(
            cum[-1]
            + math.hypot(points[i][0] - points[i - 1][0], points[i][1] - points[i - 1][1])
        )
    total = cum[-1] or 1.0

    breakpoints = [(0.0, point_modes[1] if len(point_modes) > 1 else point_modes[0])]
    for i in range(2, len(points)):
        if point_modes[i] != breakpoints[-1][1]:
            breakpoints.append((cum[i - 1] / total, point_modes[i]))
    return breakpoints


def mode_at_fraction(breakpoints: List[Tuple[float, str]], frac: float) -> str:
    if not breakpoints:
        return "walking"
    mode = breakpoints[0][1]
    for bp_frac, bp_mode in breakpoints:
        if frac >= bp_frac:
            mode = bp_mode
        else:
            break
    return mode


def _dedupe_path_points(points: List) -> List:
    """Drops literal near-duplicate points (<= 0.5 px) and keeps the final destination."""
    filtered_points = [points[0]]
    for pt in points[1:]:
        if math.hypot(pt[0] - filtered_points[-1][0], pt[1] - filtered_points[-1][1]) > 0.5:
            filtered_points.append(pt)
    if filtered_points[-1] != points[-1]:
        filtered_points.append(points[-1])
    return filtered_points


def _speed_weighted_path(
    filtered_points: List, mode_breakpoints: List[Tuple[float, str]], num_frames: int,
    speed_factors: Dict[str, float], default_factor: float,
) -> Tuple[np.ndarray, np.ndarray, float]:
    dense_n = max(num_frames * 4, 400)
    dense_arr = np.asarray(
        MapFetcher.get_smooth_path(filtered_points, dense_n, ease=True, simplify_tolerance_px=2.2),
        dtype=float,
    )
    seg_lens = np.hypot(np.diff(dense_arr[:, 0]), np.diff(dense_arr[:, 1]))
    cum_dense = np.concatenate([[0.0], np.cumsum(seg_lens)])
    total_dense = cum_dense[-1] or 1.0
    fracs = cum_dense / total_dense
    speeds = np.array(
        [speed_factors.get(mode_at_fraction(mode_breakpoints, f), default_factor) for f in fracs]
    )
    seg_speed = (speeds[:-1] + speeds[1:]) / 2.0
    virtual_seg = np.where(seg_speed > 0, seg_lens / seg_speed, seg_lens)
    virtual_cum = np.concatenate([[0.0], np.cumsum(virtual_seg)])
    total_virtual = virtual_cum[-1] or 1.0

    target = np.linspace(0.0, total_virtual, num_frames)
    idx = np.clip(np.searchsorted(virtual_cum, target), 1, len(virtual_cum) - 1)
    v0, v1 = virtual_cum[idx - 1], virtual_cum[idx]
    t = np.where(v1 > v0, (target - v0) / (v1 - v0), 0.0)
    smooth_path = dense_arr[idx - 1] + (dense_arr[idx] - dense_arr[idx - 1]) * t[:, None]

    final_seg_lens = np.hypot(np.diff(smooth_path[:, 0]), np.diff(smooth_path[:, 1]))
    total_smooth_dist = float(final_seg_lens.sum()) or 1.0
    cum_smooth_dist = np.concatenate([[0.0], np.cumsum(final_seg_lens)])
    return smooth_path, cum_smooth_dist, total_smooth_dist


def build_overview_path(
    points: List, point_modes: Optional[List[str]], num_frames: int,
    speed_factors: Dict[str, float], default_factor: float,
) -> Tuple[np.ndarray, List[Tuple[float, str]], Optional[np.ndarray], float]:
    filtered_points = _dedupe_path_points(points)
    mode_breakpoints = build_mode_breakpoints(points, point_modes) if point_modes else []
    if not mode_breakpoints:
        smooth_path = MapFetcher.get_smooth_path(
            filtered_points, num_frames, ease=True, simplify_tolerance_px=2.2
        )
        return smooth_path, mode_breakpoints, None, 1.0
    smooth_path, cum_smooth_dist, total_smooth_dist = _speed_weighted_path(
        filtered_points, mode_breakpoints, num_frames, speed_factors, default_factor
    )
    return smooth_path, mode_breakpoints, cum_smooth_dist, total_smooth_dist
