"""Scene list actions for the frontend (main.py scene_list, scene_list_check, card_styles): the rules live in scene_list.py only."""

import json
from pathlib import Path
from typing import Any, Dict

from services.vdoprocessing.videopipeline import scene_list as sl

SCENE_ACTIONS = ("scene_list", "scene_list_check", "card_styles", "components_list", "layout_preview")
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


def card_styles(payload: Dict[str, Any]) -> Dict[str, Any]:
    """{"card"?: "custom"}: the style names that card can be drawn in (built in, the user's Styles folder, card-style add-ons)."""
    from services.hudtheme import styles

    return {"success": True, "styles": styles.available(str(payload.get("card") or "custom"))}


def components_list(payload: Dict[str, Any]) -> Dict[str, Any]:
    """The installed "component" add-ons a banner can hold (hudtheme/components.py)."""
    from services.hudtheme import components

    return {"success": True, "components": components.available()}


def layout_preview(payload: Dict[str, Any]) -> Dict[str, Any]:
    """The page layout editor's Preview tab (services/layout_preview.py)."""
    from services.layout_preview import preview

    return preview(payload)


def run_scene_action(action: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        return {"scene_list": scene_list, "scene_list_check": scene_list_check, "card_styles": card_styles,
                "components_list": components_list, "layout_preview": layout_preview}[action](payload)
    except Exception as error:  # the app parses one JSON object, whatever went wrong
        return {"success": False, "error": str(error)}
