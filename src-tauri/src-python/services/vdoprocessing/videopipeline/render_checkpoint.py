# Notes: .agents/pymap/services/vdoprocessing/videopipeline/render_checkpoint.md

import hashlib
import json
from pathlib import Path
from typing import Any, Optional

from services import tuning
from services.hudtheme import layout
from services.projectfiles import NARRATION_CUES, meta_file
from services.mapfetcher.maplanguage import map_style_inputs
from services.vdoprocessing.route_inputs import labels_hash, overview_flags_hash, photo_inputs_hash, route_inputs_hash
from services.vdoprocessing.storyboard import leg as leg_board
from services.vdoprocessing.storyboard import of as storyboard_of
from services.config.upscaled_images import IMAGE_KEYS, apply_upscaled_images
from services.mapfetcher.graphicengine.pinimage import marker_inputs_hash

from .helpers import logger, output_is_valid

_RENDER_MANIFEST_NAME = ".render_manifest.json"


def _render_checkpoint_key(
    project_config_path: str,
    cleaned_route: dict,
    audio_durations: Optional[list[float]],
    audio_pauses: Optional[list[Any]],
) -> str:
    hasher = hashlib.sha256()
    try:
        with open(project_config_path, "r", encoding="utf-8") as f:
            config_data = json.load(f)
        # Rewritten by every save, whether or not anything was edited.
        config_data.pop("updated_at", None)
        hasher.update(json.dumps(config_data, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    except (OSError, ValueError):
        pass
    route_df = cleaned_route.get("route")
    if route_df is not None:
        hasher.update(route_df[["latitude", "longitude"]].round(7).to_json(orient="split").encode("utf-8"))
    summary = {
        k: v for k, v in cleaned_route.get("summary", {}).items()
        if "duration" not in k and "time" not in k
    }
    hasher.update(json.dumps(summary, sort_keys=True, default=str).encode("utf-8"))
    try:
        with open(meta_file(Path(project_config_path).parent, NARRATION_CUES), "rb") as f:
            hasher.update(f.read())  # cue times decide each walk's length
    except OSError:
        pass
    hasher.update(json.dumps(audio_durations or [], default=str).encode("utf-8"))
    hasher.update(json.dumps(audio_pauses or [], default=str).encode("utf-8"))
    hud_part = layout.fingerprint(Path(project_config_path).parent)
    if hud_part:  # only a themed project, so no other project renders again
        hasher.update(hud_part.encode("utf-8"))
    return hasher.hexdigest()


def _short_hash(value: Any) -> str:
    raw = value if isinstance(value, bytes) else json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def _add_config_parts(parts: dict, config_data: dict) -> None:
    """Adds a hash for every field of job_config.json (waypoints per field, settings per field) to `parts`."""
    for key, value in config_data.items():
        if key == "updated_at":
            continue
        if key == "waypoints" and isinstance(value, list):
            parts["route.waypoints"] = route_inputs_hash(value)
            parts["route.overview_flags"] = overview_flags_hash(value)
            parts["route.labels"] = labels_hash(value)
            parts["config.waypoints.count"] = _short_hash(len(value))
            for i, wp in enumerate(value):
                label = wp.get("label", "") if isinstance(wp, dict) else ""
                for field, field_value in (wp.items() if isinstance(wp, dict) else [("value", wp)]):
                    parts[f"config.waypoints[{i}:{label}].{field}"] = _short_hash(field_value)
        elif key == "settings" and isinstance(value, dict):
            for field, field_value in value.items():
                parts[f"config.settings.{field}"] = _short_hash(field_value)
        else:
            parts[f"config.{key}"] = _short_hash(value)


def _checkpoint_parts(
    project_config_path: str,
    cleaned_route: dict,
    audio_durations: Optional[list[float]],
    audio_pauses: Optional[list[Any]],
    config_data: Optional[dict] = None,
) -> dict:
    """Per-input hashes behind _render_checkpoint_key, so an invalidation can name what changed."""
    parts: dict = {}
    if config_data is None:
        try:
            with open(project_config_path, "r", encoding="utf-8") as f:
                config_data = json.load(f)
        except (OSError, ValueError):
            config_data = {}
    # The photos the render will show (upscaled copies where they exist).
    shown = json.loads(json.dumps(config_data))
    apply_upscaled_images(shown, Path(project_config_path).parent)
    parts["route.photos"] = photo_inputs_hash(
        [[wp.get(k) for k in IMAGE_KEYS] for wp in shown.get("waypoints") or [] if isinstance(wp, dict)]
    )
    from services.vdoprocessing.spatial_renderer.overview_checkpoint import OVERVIEW_RENDER_VERSION

    parts["route.overview_version"] = str(OVERVIEW_RENDER_VERSION)
    from services.vdoprocessing.route2vdo import LEG_RENDER_VERSION

    parts["route.leg_version"] = str(LEG_RENDER_VERSION)
    # The page layout's leg section decides the leg's shape and whether its HUD is drawn in it or laid over the page.
    from services.page_layout import leg_frame, sections_for

    if sections_for(config_data, "leg"):
        parts["route.leg_page"] = _short_hash(repr(leg_frame(config_data)))
    # An edited storyboard file (storyboard.py) changes the picture too.
    parts["route.storyboard"] = _short_hash(repr(storyboard_of((config_data.get("settings") or {}).get("overview_style"))))
    legs = leg_board()
    if not (legs.include_previous_route and legs.include_previous_pin and legs.include_previous_name):
        parts["route.leg_storyboard"] = _short_hash(repr(legs))  # absent with all on: nothing re-renders for it
    # Map labels and on-screen text follow this; a project saved before it was written has none.
    language = config_data.get("map_language")
    if language:
        parts["route.map_language"] = _short_hash(str(language))
    style_part = map_style_inputs(config_data.get("settings"))
    if style_part:
        parts["route.map_style"] = _short_hash(style_part)
    marker_part = marker_inputs_hash(shown, str(Path(project_config_path).parent))
    if marker_part:
        parts["route.markers"] = marker_part
    hud_part = layout.fingerprint(Path(project_config_path).parent)
    if hud_part:
        parts["route.hud"] = hud_part
    if any(isinstance(w, dict) and w.get("routeMode") == "ferry" for w in config_data.get("waypoints") or []):
        # The crossing's time is on the overview and the legs; absent without a ferry, so nothing else renders.
        parts["route.speeds"] = _short_hash(tuning.REPORTED_MODE_SPEED_KMH["ferry"])
    if any(isinstance(w, dict) and w.get("isStopBy") and w.get("connectToRoute") for w in config_data.get("waypoints") or []):
        parts["route.close_stopby_zoom"] = "2"
    photo_width = (config_data.get("settings") or {}).get("stopby_photo_width")
    if photo_width:
        parts["route.stopby_photo"] = _short_hash(photo_width)
    card_caption = (config_data.get("settings") or {}).get("overview_card_caption")
    if card_caption:
        parts["route.overview_cards"] = _short_hash(json.dumps(card_caption, sort_keys=True))
    total_time = (config_data.get("settings") or {}).get("total_time_minutes")
    if total_time:
        parts["route.total_time"] = _short_hash(total_time)
    lengths = [w.get("legSeconds") if isinstance(w, dict) else None for w in config_data.get("waypoints") or []]
    if any(v is not None for v in lengths):
        parts["route.leg_lengths"] = _short_hash(lengths)  # absent with none set; the leg's own key picks the one to redo
    _add_config_parts(parts, config_data)
    route_df =cleaned_route.get("route")
    if route_df is not None:
        parts["route.geometry"] = _short_hash(
            route_df[["latitude", "longitude"]].round(7).to_json(orient="split").encode("utf-8")
        )
    for key, value in cleaned_route.get("summary", {}).items():
        if "duration" not in key and "time" not in key:
            parts[f"route.summary.{key}"] = _short_hash(value)
    try:
        cues = json.loads(meta_file(Path(project_config_path).parent, NARRATION_CUES).read_text(encoding="utf-8"))
        for key, value in cues.items():
            parts[f"narration_cues.{key}"] = _short_hash(value)
    except (OSError, ValueError):
        cues = {}
    # The legs' voices: where each one's cues fall and how long it is (a moved {start} retimes its leg).
    parts["route.leg_voice"] = _short_hash([
        sorted((k, (v or {}).get("cue_times")) for k, v in cues.items() if k != "overview" and isinstance(v, dict)),
        [round(float(d or 0), 2) for d in audio_durations or []],
    ])
    for i, value in enumerate(audio_durations or []):
        parts[f"audio_durations[{i}]"] = _short_hash(value)
    for i, value in enumerate(audio_pauses or []):
        parts[f"audio_pauses[{i}]"] = _short_hash(value)
    return parts


ROUTE_CHECKPOINT_PARTS = (
    "route.waypoints", "route.overview_flags", "route.photos", "route.markers", "route.map_style",
    "route.overview_voice", "route.map_language", "route.labels", "route.overview_version", "route.leg_version",
    "route.leg_voice", "route.storyboard", "route.leg_storyboard", "route.hud", "route.speeds", "route.total_time", "route.stopby_photo", "route.close_stopby_zoom", "route.overview_cards", "route.leg_page",
    "route.leg_lengths",
)


def _describe_changed_parts(old: dict, new: dict, limit: int = 25) -> str:
    changed = sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))
    labels = [
        f"{k} ({'added' if k not in old else 'removed' if k not in new else 'changed'})"
        for k in changed
    ]
    more = f", +{len(labels) - limit} more" if len(labels) > limit else ""
    return ", ".join(labels[:limit]) + more if labels else "nothing per-part (hash format differs)"


def _legs_complete(paths) -> bool:
    """Every leg in the list has all its pieces (one deleted to remake it drops out of the next list too)."""
    import re

    from services.vdoprocessing.route2vdo import pieces_complete

    legs: dict = {}
    for p in paths:
        if m := re.match(r"(02_waypoint_\d+_)", Path(p).name):
            legs.setdefault(m.group(1), []).append(p)
    return all(pieces_complete(files) for files in legs.values())


def _route_changes(cached_parts, cached_key, checkpoint_key, checkpoint_parts, project_config_path) -> list:
    if not cached_parts:
        return [] if cached_key == checkpoint_key else ["(no per-input record)"]
    # A manifest from before route.waypoints existed falls back to the line itself.
    keys = ROUTE_CHECKPOINT_PARTS if "route.waypoints" in cached_parts else ("route.geometry",)
    old_parts = dict(cached_parts)
    # Rendered before the pause toggle was read: every stop paused then.
    try:
        with open(project_config_path, "r", encoding="utf-8") as _f:
            _wp_count = len(json.load(_f).get("waypoints", []))
    except (OSError, json.JSONDecodeError):
        _wp_count = 0
    old_parts.setdefault(
        "route.overview_flags",
        overview_flags_hash([{}] * _wp_count),
    )
    # Recorded before stop names were checked: taken as unchanged, so no project re-renders for it.
    old_parts.setdefault("route.labels", checkpoint_parts.get("route.labels"))
    return [k for k in keys if old_parts.get(k) != checkpoint_parts.get(k)]


def reuse_render_manifest(manifest_path, checkpoint_key, checkpoint_parts, project_config_path):
    overview_stale = False
    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)
        cached_paths = manifest.get("output_paths", [])
        cached_key = manifest.get("input_hash")
        cached_parts = manifest.get("input_parts")
    except (OSError, json.JSONDecodeError):
        cached_paths, cached_key, cached_parts = [], None, None
    route_changed = _route_changes(cached_parts, cached_key, checkpoint_key, checkpoint_parts, project_config_path)
    outputs_ok = bool(cached_paths) and all(output_is_valid(p) for p in cached_paths) and _legs_complete(cached_paths)
    if outputs_ok and not route_changed:
        ignored = (
            _describe_changed_parts(cached_parts, checkpoint_parts)
            if cached_parts and cached_key != checkpoint_key else ""
        )
        logger.info(
            "Step 4: route unchanged and all %d output(s) exist — skipping render.%s",
            len(cached_paths), f" Ignored changes: {ignored}" if ignored else "",
        )
        return cached_paths, False
    if cached_paths and route_changed:
        logger.info(
            "Step 4: route changed since the last render (%s) — re-rendering.",
            ", ".join(route_changed),
        )
        overview_stale = any(k not in ("route.leg_voice", "route.leg_version", "route.leg_page") for k in route_changed)
    elif cached_paths:
        missing = [p for p in cached_paths if not output_is_valid(p)]
        logger.info(
            "Step 4: route unchanged but %d output(s) missing/invalid — rendering those: %s",
            len(missing), ", ".join(Path(p).name for p in missing[:10]),
        )
    return None, overview_stale
