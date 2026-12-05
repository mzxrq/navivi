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


def _output_is_valid(path, min_bytes: int = 1024) -> bool:
    """Local copy of videopipeline/helpers.py's output_is_valid — this
    package can't import that module (videopipeline/__init__.py eagerly
    imports render_step.py, which imports spatial_renderer, so the reverse
    import would be circular; see helpers.py's own PIPELINE_LABELS note)."""
    try:
        p = Path(path)
        return p.is_file() and p.stat().st_size >= min_bytes
    except OSError:
        return False


# Bump when the overview's rendering code changes what it draws, so
# checkpointed overviews made by older code are re-rendered.
# v72: a badge resting on the route by its own stop costs less (_ROUTE_COVER_PULL_PX 260 -> 180): stop 1 stays with 2, 3.
# v71: the walker / ferry passes behind the badges and cards, not over them.
# v70: all of one zoom's photo cards share one size (the largest at which every one fits).
# v69: zoomed photo cards ring the group (out from the middle of the pins through their own), clear of pins and route;
# cards popping during a zoom-out are cut, as before v67.
# v68: zoomed photo cards shrink in a crowd (to half) until each fits right beside its own pin, clear of the rest.
# v67: a photo card popping once a zoom-out has begun is shown, not cut before it ever appeared.
# v66: course badges use the walk recap's clutter pull, numbered stops take their nearest cells, and a band of
# columns slides its row off the route and pins (Tomogashima: 4-7 left of the island, 8-11 right of it).
# v65: zoomed photo cards keep off the route line (nearest clear spot, still beside the pin).
# v64: pill badges of a cluster of numbered stops take the cells nearest their own pins (no one-block lock).
# v63: the trace no longer waits at a zoom (it rushed to catch up): a card still up at the zoom-out is cut there;
# a closed place the route loops around (神島) gets its badge beside its pin, on the line if need be.
# v62: zoomed cards stay near their pin; numbered recap badges are no longer pulled out of their S, 1, 2 … order.
# v61: zoomed photo cards also try the rings further out, so a crowd of them no longer covers one another.
# v60: a course zoom's card hold stops at the trace head's exit from the view (it ran the zoom-out late, the ferry left frame).
# v59: a badge across the route from its pin comes back beside it, a course zoom waits for its last card, and a pin
# nudged apart from its neighbours slides along the route instead of off it; v58: no white
# halo on the ferry sprite, and zoomed-in course cards keep off each other; v57: the course style arranges its pill badges the way the recap does (no leader lines, packed tight, over the map's
# clear space), a reserved box over the TOP of the badge band shortens its columns instead of wiping them out, and its
# stops are plain colour dots; v56: top HUD panels 1.5x bigger; v55: the recap sits on a plain plate and arranges its
# badges on one lattice in walked order (see CLAUDE.md "overview recap's pill badges"); v54: a return stop takes no
# number of its own. Older history: git log.
OVERVIEW_RENDER_VERSION = 94  # v94: the closing zoom's card matches the walk's; v93: a long card name widens its card; v92: blurred dark band under card names; v91: card names break before 第; v90: walk recap map not whitened; v89: themed walk recap keeps the title and totals; v88: themed walk totals bottom right, summary top right level with the title, pins clear of it, card badges clear of other cards, walk cards pop at their own size with the name inside (stop_card_spotlight); v87: card names break at words; v86: permit banner spacing, rings on permit places only, strip fill; v85: course goal hold, quiet rings, permit; v84: free card layout; v83: 3D map background, cluster zoom in every style


# The overview is reused unless one of these changed (or the file is missing).
# route_waypoints, not the drawn line: see services/vdoprocessing/route_inputs.py.
# The narration timings too: the walk stops at the voice's cues, so new cue seconds need a new video.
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


def _read_overview_inputs(path: Path) -> Dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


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
