# Notes: .agents/pymap/services/vdoprocessing/spatial_renderer/overview_checkpoint.md
"""When an overview has to be rendered again: its fingerprint and checkpoint."""

import hashlib
import json
import re
from pathlib import Path
from typing import Dict, Optional
import numpy as np
from services import video_text
from services.vdoprocessing.route_inputs import photo_inputs_hash, route_inputs_hash
from services.vdoprocessing.storyboard import for_config as storyboard_for
from .base import logger
from services.projectfiles import output_is_valid as _output_is_valid, read_json_object as _read_overview_inputs


OVERVIEW_RENDER_VERSION = 95  # v95: the course overview cuts to the closing zoom, no dissolve; v94: the closing zoom's card matches the walk's; v93: a long card name widens its card; v92: blurred dark band under card names; v91: card names break before 第; v90: walk recap map not whitened; v89: themed walk recap keeps the title and totals; v88: themed walk totals bottom right, summary top right level with the title, pins clear of it, card badges clear of other cards, walk cards pop at their own size with the name inside (stop_card_spotlight); v87: card names break at words; v86: permit banner spacing, rings on permit places only, strip fill; v85: course goal hold, quiet rings, permit; v84: free card layout; v83: 3D map background, cluster zoom in every style


_OVERVIEW_CHECKPOINT_PARTS = (
    "render_version", "route_waypoints", "photos", "config.overview_cue_seconds", "config.overview_audio_seconds",
    "job_config.map_language", "video_text", "config.sub_course_overview", "config.hud",
)


# Rendered before route_waypoints was recorded: fall back to the drawn line.
_LEGACY_CHECKPOINT_PARTS = ("render_version", "arg.points", "arg.point_modes")


# Config flags about the checkpoint itself, not the picture.
_FINGERPRINT_SKIP_CONFIG = {"checkpoint_enabled", "overview_rerender"}


# Waypoint fields only the walking legs/audio use; the overview never reads them.
_FINGERPRINT_SKIP_WAYPOINT = {"narration", "arrivingNarration", "attractionNarration", "audioUrl"}


_OBJECT_ADDRESS_RE = re.compile(r" at 0x[0-9a-fA-F]+")


def _fingerprint_plain(obj):
    if isinstance(obj, np.ndarray):
        return "ndarray:" + hashlib.sha256(np.ascontiguousarray(obj).tobytes()).hexdigest()
    if hasattr(obj, "tolist"):
        return obj.tolist()
    return _OBJECT_ADDRESS_RE.sub("", str(obj))


def _fingerprint_hash(obj) -> str:
    blob = json.dumps(obj, sort_keys=True, ensure_ascii=False, default=_fingerprint_plain)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _overview_fingerprint_parts(config: Dict, job_config: Optional[Dict], bg_path, render_args: Dict) -> Dict[str, str]:
    """Short hash per overview input, so a re-render can say what changed."""
    parts: Dict[str, str] = {"render_version": str(OVERVIEW_RENDER_VERSION)}
    parts["storyboard"] = _fingerprint_hash(repr(storyboard_for(config or {})))[:16]  # an edited file renders again
    try:
        parts["background_image"] = hashlib.sha256(Path(bg_path).read_bytes()).hexdigest()[:16]
    except OSError:
        parts["background_image"] = "missing"
    for key, value in render_args.items():
        parts[f"arg.{key}"] = _fingerprint_hash(value)[:16]
    parts["photos"] = photo_inputs_hash(render_args.get("popups"))
    if video_text.current_language() != video_text.DEFAULT_LANGUAGE:
        parts["video_text"] = video_text.current_language()  # absent for Japanese: old overviews stay valid
    for key, value in (config or {}).items():
        if key not in _FINGERPRINT_SKIP_CONFIG:
            parts[f"config.{key}"] = _fingerprint_hash(value)[:16]
    for key, value in (job_config or {}).items():
        if key == "updated_at":
            continue
        if key == "waypoints" and isinstance(value, list):
            parts["route_waypoints"] = route_inputs_hash(value)
            for i, wp in enumerate(value):
                if isinstance(wp, dict):
                    wp = {k: v for k, v in wp.items() if k not in _FINGERPRINT_SKIP_WAYPOINT}
                parts[f"job_config.waypoints[{i}]"] = _fingerprint_hash(wp)[:16]
        else:
            parts[f"job_config.{key}"] = _fingerprint_hash(value)[:16]
    return parts


def _checkpoint_reusable(
    enabled: bool, overview_path: str, inputs_path: Path, fingerprint_parts: Dict[str, str]
) -> bool:
    """True when the finished overview file's route inputs are unchanged since it was rendered."""
    if not (enabled and _output_is_valid(overview_path)):
        return False
    old_parts = _read_overview_inputs(inputs_path).get("parts") or {}
    changed = sorted(
        k for k in set(old_parts) | set(fingerprint_parts)
        if old_parts.get(k) != fingerprint_parts.get(k)
    )
    keys = _OVERVIEW_CHECKPOINT_PARTS if "route_waypoints" in old_parts else _LEGACY_CHECKPOINT_PARTS
    route_changed = [k for k in keys if k in changed] if old_parts else [
        "no per-input record from the earlier render"
    ]
    if not route_changed:
        logger.info(
            "Overview route unchanged — reusing %s%s", overview_path,
            f" (ignored changes: {', '.join(changed[:25])})" if changed else "",
        )
        return True
    logger.info(
        "Overview route changed since it was rendered (%s) — re-rendering.",
        ", ".join(route_changed),
    )
    return False
