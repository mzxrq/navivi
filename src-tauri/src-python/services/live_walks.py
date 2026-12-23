"""What the video editor asks before it plays walks live or exports: Python alone decides what is out of date."""

import json
import os
import shutil
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

_KEEP_DAYS = 30


def live_walks(config_path: str) -> List[Dict[str, Any]]:
    """Each walk that has a video or a draft: its color now, whether the video has it all, and its live plan when it has one to play."""
    from services.hudtheme.model import resolve_theme
    from services.projectfiles import live_cache_dir, read_json_object
    from services.vdoprocessing.route2vdo import input_hash, leg_clips
    from services.vdoprocessing.videopipeline.helpers import project_video_dir, walk_color

    path = Path(config_path)
    config = json.loads(path.read_text(encoding="utf-8"))
    settings, stops = config.get("settings") or {}, config.get("waypoints") or []
    theme = (settings.get("hud") or {}).get("theme")
    themed = bool(settings.get("hud")) and resolve_theme(theme, [], 0.0) is not None
    route, plans = project_video_dir(config.get("directory_path") or path.parent) / "route", live_cache_dir(path.parent)
    _sweep(plans)
    drafted = {int(p.parent.name) for p in plans.glob("[0-9][0-9]*/draft.json")}
    walks = [{
        "leg": leg, "color": walk_color(settings, stops[leg - 1] if 0 < leg <= len(stops) else {}),
        "recorded": False, "plan": _plan(plans / f"{leg:02d}"),
    } for leg in sorted(drafted)]
    for noted in sorted(route.glob("02_waypoint_*_inputs.json")):
        number = noted.name.split("_")[2]
        if not number.isdigit() or int(number) in drafted or not leg_clips(route, f"02_waypoint_{number}_*.mp4"):
            continue
        if themed != any(route.glob(f"02_waypoint_{number}_*.cards.json")):
            continue  # its info boxes are drawn in: recording it alone would lose them ("Make cards editable" keeps them)
        leg, parts = int(number), read_json_object(noted).get("parts") or {}
        color = walk_color(settings, stops[leg - 1] if 0 < leg <= len(stops) else {})  # 00: the added start
        walks.append({
            "leg": leg, "color": color,
            "recorded": parts.get("kw.walker_color") in (None, input_hash(color)),
            "plan": _current_plan(plans / number, parts),
        })
    return sorted(walks, key=lambda walk: walk["leg"])


def _current_plan(folder: Path, parts: Dict[str, str]) -> Optional[Dict[str, Any]]:
    from services.projectfiles import read_json_object
    from services.vdoprocessing.route2vdo import leg_changed_parts

    if leg_changed_parts(parts, read_json_object(folder / "inputs.json").get("inputs") or {}):
        return None
    return _plan(folder)


def _plan(folder: Path) -> Optional[Dict[str, Any]]:
    from services.projectfiles import read_json_object
    from services.vdoprocessing.pydeckrecorder.live_plan import VERSION

    noted = read_json_object(folder / "inputs.json")
    if noted.get("version") != VERSION:
        return None
    plan = folder / "plan.json"
    if not plan.is_file():
        return None
    return {"path": str(plan), "made": int(plan.stat().st_mtime * 1000), **(noted.get("shape") or {})}


def _sweep(open_project: Path) -> None:
    if open_project.is_dir():
        os.utime(open_project)
    before = time.time() - _KEEP_DAYS * 86400
    for folder in open_project.parent.glob("*-????????"):
        try:
            if folder.stat().st_mtime < before:
                shutil.rmtree(folder)
        except OSError:
            pass
