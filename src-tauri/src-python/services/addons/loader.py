"""Imports a code add-on's class, and only if the user enabled it (docs/ADDON_PLAN.md section 5, rules 1 and 2).

The enabled list is `enabled.json` inside the add-ons folder: `{"enabled": ["robot"]}`, written by the app's own
settings screen. It is read from there and from nowhere else: not from `job_config.json`, not from a project folder,
so a shared project or `.nvv` can never switch an add-on on. Add-ons that ship inside the app run without being listed.
"""

from __future__ import annotations

import importlib.util
import json
import sys

from services import addons
from services.addons.manifest import Manifest, ManifestError

ENABLED_FILE = "enabled.json"


def enabled_ids() -> set[str]:
    """The ids the user switched on; nothing (not an error) when the file is missing or unreadable."""
    try:
        data = json.loads((addons.user_dir() / ENABLED_FILE).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return set()
    ids = data.get("enabled") if isinstance(data, dict) else None
    return {i for i in ids if isinstance(i, str)} if isinstance(ids, list) else set()


def load(manifest: Manifest, *, check_enabled: bool = True) -> type:
    """The class named by the manifest's `entry` ("module:Class"). Any failure is a ManifestError naming the add-on.
    shortcut: the module is one file, `<folder>/<module>.py` (dots mean folders); an add-on that needs helpers
    reads them itself. Allow imports between its own files when a real add-on asks.
    `check_enabled=False` exists only for `addon_check`, run by an author on a folder they chose; the app never passes it."""
    if not manifest.runs_code:
        raise ManifestError(f"{manifest.id}: a data add-on has no code to load")
    builtin = addons.BUILTIN_DIR in manifest.folder.parents
    if check_enabled and not builtin and manifest.id not in enabled_ids():
        raise ManifestError(f"{manifest.id}: this add-on is not enabled")
    module_name, _, class_name = (manifest.entry or "").partition(":")
    file = manifest.folder.joinpath(*module_name.split(".")).with_suffix(".py")
    if manifest.folder.resolve() not in file.resolve().parents or not file.is_file():
        raise ManifestError(f"{manifest.id}: {module_name}.py is not in the add-on's folder")
    name = f"navivi_addon_{manifest.id}.{module_name}"
    module = sys.modules.get(name)
    try:
        if module is None:
            spec = importlib.util.spec_from_file_location(name, file)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
        found = getattr(module, class_name)
    except Exception as error:  # an add-on is someone else's code: whatever it raises, it fails alone
        sys.modules.pop(name, None)
        raise ManifestError(f"{manifest.id}: {type(error).__name__}: {error}") from None
    if not isinstance(found, type):
        raise ManifestError(f"{manifest.id}: {class_name} is not a class")
    return found
