# Notes: .agents/pymap/services/vdoprocessing/videopipeline/helpers.md
"""Shared constants and small pure helpers used across the pipeline steps."""

from pathlib import Path
from typing import Optional

import numpy as np
import pyproj

from services.logger.logger import setup_logger
from services import tuning
from services.projectfiles import output_is_valid  # noqa: F401 - the steps take it from here

logger = setup_logger("VideoPipeline")

PIPELINE_LABELS = tuning.PIPELINE_LABELS

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_FRONTEND_CONFIG = (
    BASE_DIR
    / "data"
    / "inputs"
    / "gpsdata"
    / "processdata"
    / "json"
    / "example_frontend.json"
)
DEFAULT_MAP_BACKGROUND = (
    BASE_DIR / "data" / "inputs" / "fullmap_image" / "map_background.png"
)

_WGS84_TO_WEBMERCATOR = pyproj.Transformer.from_crs(
    "EPSG:4326", "EPSG:3857", always_xy=True
)


def skip_rich_media(settings: dict) -> bool:
    """Fast Render Mode: no TTS and no attraction clips."""
    return bool(settings.get("skip_rich_media", False))


def attraction_videos_enabled(settings: dict) -> bool:
    return bool(settings.get("enable_attraction_videos", True)) and not skip_rich_media(settings)


def has_attraction_media(waypoint) -> bool:
    """A photo to animate, or the user's own videos, for the stop's attraction clip."""
    return isinstance(waypoint, dict) and bool(waypoint.get("popup_image") or waypoint.get("videos"))


def safe_label(label, fallback: str) -> str:
    cleaned = "".join(
        char for char in str(label) if char.isalnum() or char in (" ", "_", "-")
    ).strip().replace(" ", "_")
    return cleaned or fallback


def waypoint_audio_filename(idx: int, label) -> str:
    """Canonical TTS audio filename for waypoint `idx` (0-based)."""
    return f"02_waypoint_{idx + 1:02d}_{safe_label(label, f'leg{idx + 1}')}.wav"


def attraction_output_filename(idx: int, label) -> str:
    return f"04_attraction_{idx:02d}_{safe_label(label, f'waypoint_{idx}')}.mp4"


def attraction_audio_filename(idx: int, label) -> str:
    return f"04_attraction_{idx:02d}_{safe_label(label, f'waypoint_{idx}')}.wav"


def project_audio_dir(project_dir) -> Path:
    return Path(project_dir) / "assets" / "audio"


def project_video_dir(project_dir) -> Path:
    return Path(project_dir) / "assets" / "video"


def project_export_dir(project_dir) -> Path:
    """<project>/export: only the finished videos the user exports."""
    return Path(project_dir) / "export"


def project_route_video_dir(project_dir) -> Path:
    return project_video_dir(project_dir) / "route"


def project_attraction_video_dir(project_dir) -> Path:
    return project_video_dir(project_dir) / "attraction"


def project_subtitle_dir(project_dir) -> Path:
    return Path(project_dir) / "assets" / "subtitles"


def _project_route_to_pixels(
    lats,
    lons,
    extent: tuple[float, float, float, float],
    img_width_px: int,
    img_height_px: int,
) -> list[list[float]]:
    """Helper to convert GPS coordinates to pixel space on the map."""
    # [NOTE] [Map] extent is (west, east, south, north) in Web Mercator meters — unpack order must match webtiles.fetch_mosaic's extent convention or pixels land mirrored/flipped.
    w, e, s, n = extent
    merc_x, merc_y = _WGS84_TO_WEBMERCATOR.transform(lons, lats)
    px = (np.asarray(merc_x) - w) / (e - w) * img_width_px
    py = (n - np.asarray(merc_y)) / (n - s) * img_height_px
    return [[float(x), float(y)] for x, y in zip(px, py)]


def _find_leg_cache_key(
    from_wp: dict, to_wp: dict, routing_cache: dict
) -> Optional[str]:
    if not routing_cache:
        return None
    from_lat, from_lng = from_wp.get("lat"), from_wp.get("lng", from_wp.get("lon"))
    to_lat, to_lng = to_wp.get("lat"), to_wp.get("lng", to_wp.get("lon"))
    if from_lat is None or to_lat is None:
        return None

    best_key, best_dist = None, float("inf")
    for route_key in routing_cache:
        parts = route_key.split("|")
        if len(parts) < 3:
            continue
        try:
            s_lat, s_lng = (float(v) for v in parts[0].split(","))
            e_lat, e_lng = (float(v) for v in parts[1].split(","))
        except ValueError:
            continue
        dist = (
            (s_lat - from_lat) ** 2 + (s_lng - from_lng) ** 2
            + (e_lat - to_lat) ** 2 + (e_lng - to_lng) ** 2
        )
        if dist < best_dist:
            best_dist, best_key = dist, route_key

    # [NOTE] [Util] ~0.0005 in summed-squared-degrees is well under a city block — reject anything looser so an unrelated cache entry never gets matched.
    if best_key is None or best_dist > 0.0005:
        return None
    return best_key


def _resolve_leg_mode_from_cache(
    from_wp: dict, to_wp: dict, routing_cache: dict
) -> Optional[str]:
    best_key = _find_leg_cache_key(from_wp, to_wp, routing_cache)
    if best_key is None:
        return None
    parts = best_key.split("|")
    if len(parts) < 3:
        return None
    return parts[2].strip().lower() or None


def _resolve_leg_geometry_from_cache(
    from_wp: dict, to_wp: dict, routing_cache: dict
) -> Optional[list[list[float]]]:
    best_key = _find_leg_cache_key(from_wp, to_wp, routing_cache)
    if best_key is None:
        return None
    geometry = routing_cache.get(best_key)
    if not isinstance(geometry, list) or len(geometry) < 2:
        return None
    return geometry


def leg_line_color_rgb(waypoint: dict) -> Optional[list[int]]:
    """A waypoint's own colour for the leg leaving it (`lineColor`, RGB), if set."""
    return _rgb(waypoint.get("lineColor")) if isinstance(waypoint, dict) else None


def walk_color(settings: dict, stop: dict, mode: Optional[str] = None) -> Optional[list[int]]:
    """The walk's color (src/utils/walkColor.ts is the same rule): its stop's, its travel mode's, the project's, or None."""
    mode = str(mode or stop.get("routeMode") or "walking").lower()
    per_mode = settings.get("mode_line_colors")
    of_mode = per_mode.get(tuning.MODE_ALIASES.get(mode, mode)) if isinstance(per_mode, dict) else None
    return leg_line_color_rgb(stop) or _rgb(of_mode) or _rgb(settings.get("line_color"))


def _rgb(value) -> Optional[list[int]]:
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        try:
            return [max(0, min(255, int(c))) for c in value[:3]]
        except (TypeError, ValueError):
            return None
    return None


def _build_point_colors(
    num_points: int, wp_indices: list[int], waypoints: list[dict]
) -> list[Optional[tuple[int, int, int]]]:
    colors: list[Optional[tuple[int, int, int]]] = [None] * num_points
    boundaries = list(wp_indices) + [num_points - 1]
    prev_end = 0
    current = None
    for leg_idx, end_idx in enumerate(boundaries):
        if 0 < leg_idx < len(waypoints):
            departing = waypoints[leg_idx - 1]
            # An unconnected stop-by starts no leg (onRoute in courses.ts).
            if not departing.get("isStopBy") or departing.get("connectToRoute"):
                rgb = leg_line_color_rgb(departing)
                current = tuple(reversed(rgb)) if rgb else None
        for i in range(prev_end, min(end_idx + 1, num_points)):
            colors[i] = current
        prev_end = end_idx + 1
    return colors


def _build_point_modes(
    num_points: int,
    wp_indices: list[int],
    waypoints: list[dict],
    routing_cache: Optional[dict] = None,
) -> list[str]:
    modes = ["walking"] * num_points
    if num_points == 0:
        return modes

    mode_aliases = tuning.MODE_ALIASES

    boundaries = list(wp_indices) + [num_points - 1]
    prev_end = 0
    current_mode = "walking"
    for leg_idx, end_idx in enumerate(boundaries):
        # [NOTE] [Animation] boundaries[leg_idx] is where waypoint `leg_idx` sits; the leg ending there departs from waypoint `leg_idx - 1`. leg_idx == 0 has no real leg before it, and leg_idx == len(waypoints) is the trailing stretch past the last waypoint — both just keep whatever current_mode already is.
        if 0 < leg_idx < len(waypoints):
            from_wp, to_wp = waypoints[leg_idx - 1], waypoints[leg_idx]
            leg_mode = from_wp.get("routeMode")
            if not leg_mode:
                leg_mode = _resolve_leg_mode_from_cache(from_wp, to_wp, routing_cache)
            if leg_mode:
                leg_mode = str(leg_mode).lower()
                current_mode = mode_aliases.get(leg_mode, leg_mode)
        for i in range(prev_end, min(end_idx + 1, num_points)):
            modes[i] = current_mode
        prev_end = end_idx + 1
    return modes
