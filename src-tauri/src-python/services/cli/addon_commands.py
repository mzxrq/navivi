"""Add-on actions for the frontend (main.py addons_list, addon_install, addon_remove). Nothing here imports an
add-on's code."""

from pathlib import Path
from typing import Any, Callable, Dict

from services import addons
from services.addons.install import install, remove
from services.addons.loader import enabled_ids

ADDON_ACTIONS = ("addons_list", "addon_install", "addon_remove")


def addons_list(_payload: Dict[str, Any]) -> Dict[str, Any]:
    """Every add-on found, with its settings schema (for a generated form), and every folder that could not be read
    with the reason. `builtin` add-ons ship with the app; the rest were installed by the user."""
    found = addons.found()
    on = enabled_ids()
    return {
        "success": True,
        "userDir": str(addons.user_dir()),
        "addons": [
            {
                "id": m.id, "name": m.name, "version": m.version, "kind": m.kind, "runsCode": m.runs_code,
                "renderVersion": m.render_version, "settings": m.settings, "folder": str(m.folder),
                "builtin": addons.BUILTIN_DIR in m.folder.parents,
                # What the app may offer: data add-ons need no switch, a code add-on runs only once the user enabled it.
                "enabled": not m.runs_code or addons.BUILTIN_DIR in m.folder.parents or m.id in on,
            }
            for m in sorted(found.addons.values(), key=lambda m: (m.kind, m.id))
        ],
        "problems": [{"folder": folder, "error": error} for folder, error in sorted(found.problems.items())],
    }


def addon_install(payload: Dict[str, Any]) -> Dict[str, Any]:
    """{"path": a .nvaddon, "confirmCode": true once the user has agreed that a code add-on may run on this PC}."""
    manifest = install(Path(str(payload.get("path") or "")), addons.user_dir(), allow_code=payload.get("confirmCode") is True)
    return {"success": True, "id": manifest.id, "name": manifest.name, "kind": manifest.kind,
            "runsCode": manifest.runs_code}


def addon_remove(payload: Dict[str, Any]) -> Dict[str, Any]:
    """{"id": ...}: deletes an installed add-on, never a built-in one."""
    remove(str(payload.get("id") or ""), addons.user_dir(), addons.found())
    return {"success": True}


_HANDLERS: Dict[str, Callable[[Dict[str, Any]], Dict[str, Any]]] = {
    "addons_list": addons_list, "addon_install": addon_install, "addon_remove": addon_remove}


def run_addon_action(action: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """The JSON reply for one add-on action; a failure is {"success": False, "error"}, never an exception."""
    try:
        return _HANDLERS[action](payload)
    except Exception as error:  # the app parses one JSON object, whatever went wrong
        return {"success": False, "error": str(error)}
