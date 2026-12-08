"""Add-on actions for the frontend (main.py addons_list). Reading only: nothing here imports an add-on's code."""

from typing import Any, Callable, Dict

from services import addons

ADDON_ACTIONS = ("addons_list",)


def addons_list(_payload: Dict[str, Any]) -> Dict[str, Any]:
    """Every add-on found, with its settings schema (for a generated form), and every folder that could not be read
    with the reason. `builtin` add-ons ship with the app; the rest were installed by the user."""
    found = addons.found()
    return {
        "success": True,
        "userDir": str(addons.user_dir()),
        "addons": [
            {
                "id": m.id, "name": m.name, "version": m.version, "kind": m.kind, "runsCode": m.runs_code,
                "renderVersion": m.render_version, "settings": m.settings, "folder": str(m.folder),
                "builtin": addons.BUILTIN_DIR in m.folder.parents,
            }
            for m in sorted(found.addons.values(), key=lambda m: (m.kind, m.id))
        ],
        "problems": [{"folder": folder, "error": error} for folder, error in sorted(found.problems.items())],
    }


_HANDLERS: Dict[str, Callable[[Dict[str, Any]], Dict[str, Any]]] = {"addons_list": addons_list}


def run_addon_action(action: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """The JSON reply for one add-on action; a failure is {"success": False, "error"}, never an exception."""
    try:
        return _HANDLERS[action](payload)
    except Exception as error:  # the app parses one JSON object, whatever went wrong
        return {"success": False, "error": str(error)}
