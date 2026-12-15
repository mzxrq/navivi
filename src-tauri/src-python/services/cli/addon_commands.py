"""Add-on actions for the frontend (main.py addons_list, addon_install, addon_remove, addon_enable,
addon_catalog,
addon_install_catalog). Nothing here imports an add-on's code."""

import json
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict

from services import addons
from services.addons.catalog import download, listing
from services.addons.deps import install_requirements
from services.addons.install import install, remove
from services.addons.loader import ENABLED_FILE, enabled_ids
from services.projectfiles import write_json_atomic

ADDON_ACTIONS = ("addons_list", "addon_install", "addon_remove", "addon_enable", "addon_catalog",
                 "addon_install_catalog", "addon_action", "addon_setup")


def _translation(folder: Path, lang: str) -> Dict[str, Any]:
    """`<add-on>/locales/<lang>.json`: {"name": ..., "settings": {field: label}}; nothing when absent or unreadable."""
    if not lang.isalpha():  # the lang becomes a file name
        return {}
    try:
        data = json.loads((folder / "locales" / f"{lang}.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _labelled(settings: Dict[str, Any], labels: Any) -> Dict[str, Any]:
    if not isinstance(labels, dict):
        return settings
    return {k: {**v, "label": labels[k]} if isinstance(labels.get(k), str) else v for k, v in settings.items()}


def _theme_layout(folder: Path) -> Dict[str, str]:
    """{"layout": a theme's page layout template}, or nothing when it has none that can be read."""
    try:
        return {"layout": (folder / "layout.navilayout.json").read_text(encoding="utf-8-sig")}
    except (OSError, UnicodeDecodeError):
        return {}


def _narration_style(folder: Path) -> Dict[str, Any]:
    """{"style": the pack's style.json} for a narration-style add-on, or nothing when it cannot be read."""
    try:
        return {"style": json.loads((folder / "style.json").read_text(encoding="utf-8-sig"))}
    except (OSError, UnicodeDecodeError, ValueError):
        return {}


def addons_list(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Every add-on found, with its settings schema (for a generated form), and every folder that could not be read
    with the reason. `builtin` add-ons ship with the app; the rest were installed by the user. With {"lang": "ja"} an
    add-on's own locales/ja.json gives its `name` and, per setting, a `label`."""
    lang = str(payload.get("lang") or "")
    addons.user_dir().mkdir(parents=True, exist_ok=True)  # the settings screen opens it in the file manager
    found = addons.found()
    on = enabled_ids()
    tr = {m.id: _translation(m.folder, lang) if lang else {} for m in found.addons.values()}
    return {
        "success": True,
        "userDir": str(addons.user_dir()),
        "addons": [
            {
                "id": m.id, "name": tr[m.id].get("name") if isinstance(tr[m.id].get("name"), str) else m.name, "version": m.version, "kind": m.kind, "runsCode": m.runs_code,
                "renderVersion": m.render_version, "settings": _labelled(m.settings, tr[m.id].get("settings")), "folder": str(m.folder),
                "builtin": addons.BUILTIN_DIR in m.folder.parents,
                **(_theme_layout(m.folder) if m.kind == "theme" else {}),
                **(_narration_style(m.folder) if m.kind == "narration-style" else {}),
                # What the app may offer: data add-ons need no switch, a code add-on runs only once the user enabled it.
                "enabled": not m.runs_code or addons.BUILTIN_DIR in m.folder.parents or m.id in on,
            }
            for m in sorted(found.addons.values(), key=lambda m: (m.kind, m.id))
        ],
        "problems": [{"folder": folder, "error": error} for folder, error in sorted(found.problems.items())],
    }


def addon_catalog(payload: Dict[str, Any]) -> Dict[str, Any]:
    """{"lang"}: the online add-ons, each "install", "installed" or "update"."""
    return {"success": True, "addons": listing(addons.found(), str(payload.get("lang") or ""))}


def _switch_off(ident: str) -> None:
    """Drops an id from enabled.json: new or removed code under an old id must be switched on again by the user."""
    ids = enabled_ids()
    if ident in ids:
        write_json_atomic(addons.user_dir() / ENABLED_FILE, {"enabled": sorted(ids - {ident})})


def _install(path: Path, confirm: bool, expect_id: str | None = None) -> Dict[str, Any]:
    folder = addons.user_dir().resolve()
    taken = frozenset(i for i, m in addons.found().addons.items() if m.runs_code and m.folder.parent.resolve() != folder)
    # Packages first: without them it cannot run, and a failed update must leave the working version in place.
    manifest = install(path, addons.user_dir(), allow_code=confirm, taken=taken, expect_id=expect_id,
                       prepare=install_requirements)
    _switch_off(manifest.id)
    return {"success": True, "id": manifest.id, "name": manifest.name, "kind": manifest.kind,
            "runsCode": manifest.runs_code}


def addon_install(payload: Dict[str, Any]) -> Dict[str, Any]:
    """{"path": a .nvaddon, "confirmCode": true once the user has agreed that a code add-on may run on this PC}."""
    return _install(Path(str(payload.get("path") or "")), payload.get("confirmCode") is True)


def addon_install_catalog(payload: Dict[str, Any]) -> Dict[str, Any]:
    """{"id", "confirmCode"}: addon_install of the listed add-on, downloaded first."""
    ident = str(payload.get("id") or "")
    with tempfile.TemporaryDirectory() as tmp:
        return _install(download(ident, Path(tmp)), payload.get("confirmCode") is True, expect_id=ident)


def addon_remove(payload: Dict[str, Any]) -> Dict[str, Any]:
    """{"id": ...}: deletes an installed add-on, never a built-in one."""
    remove(str(payload.get("id") or ""), addons.user_dir(), addons.found())
    _switch_off(str(payload.get("id") or ""))
    return {"success": True}


def addon_enable(payload: Dict[str, Any]) -> Dict[str, Any]:
    """{"id", "enabled": bool}: switches a code add-on on or off in enabled.json, keeping the other ids."""
    ident, on = str(payload.get("id") or ""), payload.get("enabled") is True
    manifest = addons.found().addons.get(ident)
    if manifest is None or not manifest.runs_code:
        raise ValueError(f"{ident}: no installed add-on of this id that runs code")
    ids = enabled_ids() - {ident} | ({ident} if on else set())
    write_json_atomic(addons.user_dir() / ENABLED_FILE, {"enabled": sorted(ids)})
    return {"success": True, "enabled": on}


def _call_addon(payload: Dict[str, Any], prefix: str, args: tuple) -> Dict[str, Any]:
    """Runs `<prefix><action>` on an instance of an enabled add-on's entry class (so its constructor takes no arguments): the one place a new add-on action is routed, so a
    new action needs no Rust or main.py change. `loader.load` refuses an add-on that is not installed, not a code
    add-on or not enabled, so Rust has no list to keep."""
    from services.addons.loader import load
    ident, action = str(payload.get("addonId") or ""), str(payload.get("action") or "")
    manifest = addons.found().addons.get(ident)
    if manifest is None:
        raise ValueError(f"{ident}: no installed add-on of this id")
    method = getattr(load(manifest)(), f"{prefix}{action}", None) if action.isidentifier() else None
    if not callable(method):
        raise ValueError(f"{ident}: no {prefix.rstrip('_')} '{action}'")
    return {"success": True, **(method(*args) or {})}


def addon_action(payload: Dict[str, Any]) -> Dict[str, Any]:
    """{"addonId", "action", "payload"?}: a quick call, `def action_<action>(payload: dict) -> dict` on the add-on's class."""
    return _call_addon(payload, "action_", (payload.get("payload") or {},))


def addon_setup(payload: Dict[str, Any]) -> Dict[str, Any]:
    """{"addonId", "action"}: a long install, `def setup_<action>() -> dict` on the add-on's class; progress goes to stderr."""
    return _call_addon(payload, "setup_", ())


_HANDLERS: Dict[str, Callable[[Dict[str, Any]], Dict[str, Any]]] = {
    "addons_list": addons_list, "addon_install": addon_install, "addon_remove": addon_remove,
    "addon_enable": addon_enable, "addon_catalog": addon_catalog,
    "addon_install_catalog": addon_install_catalog,
    "addon_action": addon_action, "addon_setup": addon_setup}


def run_addon_action(action: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """The JSON reply for one add-on action; a failure is {"success": False, "error"}, never an exception."""
    try:
        return _HANDLERS[action](payload)
    except Exception as error:  # the app parses one JSON object, whatever went wrong
        return {"success": False, "error": str(error)}
