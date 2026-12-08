"""Scene list actions for the frontend (main.py scene_list, scene_list_check): the rules live in scene_list.py only."""

import json
from pathlib import Path
from typing import Any, Dict

from services.vdoprocessing.videopipeline import scene_list as sl

SCENE_ACTIONS = ("scene_list", "scene_list_check")
_LABELS = {sl.INTRO: "Intro", sl.OVERVIEW: "Overview map", sl.LEGS: "Legs", sl.FINALE: "Finale",
           sl.OUTRO: "Outro", sl.SUB_COURSE: "Sub course"}


def scene_list(payload: Dict[str, Any]) -> Dict[str, Any]:
    """{"job_config": path, "settings"?: the editor's unsaved settings}: the project's scenes (its own list, else the
    default), and the ones left out."""
    config = json.loads(Path(str(payload.get("job_config") or "")).read_text(encoding="utf-8"))
    if isinstance(payload.get("settings"), dict):
        config["settings"] = {**(config.get("settings") or {}), **payload["settings"]}
    has_sub = bool(config.get("sub_course"))
    scenes = sl.scenes_of(config, has_sub)
    uses = sl.used(scenes)
    return {
        "success": True,
        "scenes": [{"use": s["use"], "label": _LABELS[s["use"]], "required": s["use"] in sl.REQUIRED, "listed": True}
                   for s in scenes],
        "available": [u for u in sl.ORDER if u not in uses],
        "isDefault": config.get("scenes") is None,
    }


def scene_list_check(payload: Dict[str, Any]) -> Dict[str, Any]:
    """{"scenes": [...]}: whether the list could run, with the rule it breaks if not."""
    sl.scenes_of({"scenes": payload.get("scenes", "missing")})
    return {"success": True}


def run_scene_action(action: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        return {"scene_list": scene_list, "scene_list_check": scene_list_check}[action](payload)
    except Exception as error:  # the app parses one JSON object, whatever went wrong
        return {"success": False, "error": str(error)}
