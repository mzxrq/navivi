"""Reads and checks an add-on's addon.json. One plain message per bad field. Reading only: nothing here imports
an add-on's code (docs/ADDON_PLAN.md section 5)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from services.addon_sdk import API_VERSION

KINDS = ("theme", "card-style", "storyboard", "component", "scene", "voice", "clip-effect", "script-writer", "importer")
DATA_KINDS = ("theme", "card-style", "storyboard", "component")
# The `api` numbers this app accepts. Policy (docs/addons/README.md): a breaking change raises API_VERSION and the core keeps
# the previous number for one release, i.e. this becomes `frozenset({API_VERSION, API_VERSION - 1})` for that release.
SUPPORTED_API = frozenset({API_VERSION})
_ID = re.compile(r"[a-z0-9][a-z0-9-]*")
_ENTRY = re.compile(r"[A-Za-z_]\w*(\.[A-Za-z_]\w*)*:[A-Za-z_]\w*")  # module:Class, never a path
_SETTING_TYPES = {"number": (int, float), "text": str, "switch": bool, "choice": str}


class ManifestError(ValueError):
    """The add-on cannot be used; the message says why."""


@dataclass(frozen=True)
class Manifest:
    id: str
    name: str
    version: str
    kind: str
    folder: Path
    entry: str | None
    render_version: int
    settings: dict[str, dict]

    @property
    def runs_code(self) -> bool:
        return self.kind not in DATA_KINDS


def read_manifest(folder: Path) -> Manifest:
    path = folder / "addon.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise ManifestError(f"addon.json cannot be read: {error}") from None
    if not isinstance(data, dict):
        raise ManifestError("addon.json must hold an object")
    ident = data.get("id")
    if not isinstance(ident, str) or not _ID.fullmatch(ident):
        raise ManifestError("id: lower-case letters, digits and '-' only")
    for key in ("name", "version"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise ManifestError(f"{key}: missing")
    kind = data.get("kind")
    if kind not in KINDS:
        raise ManifestError(f"kind: one of {', '.join(KINDS)}")
    api = data.get("api")
    if type(api) is not int or api not in SUPPORTED_API:
        newer = type(api) is int and api > max(SUPPORTED_API)
        raise ManifestError(
            f"api: this add-on needs a newer Navivi (it says {api}, this app supports {_numbers()})" if newer
            else f"api: this app supports {_numbers()}, the add-on says {api!r}")
    entry = data.get("entry")
    if kind in DATA_KINDS:
        if entry is not None:
            raise ManifestError("entry: a data add-on has no code")
    elif not isinstance(entry, str) or not _ENTRY.fullmatch(entry):
        raise ManifestError("entry: 'module:Class' is required")
    render_version = data.get("renderVersion", 1)
    if type(render_version) is not int or render_version < 1:
        raise ManifestError("renderVersion: a whole number from 1")
    settings = data.get("settings", {})
    if not isinstance(settings, dict):
        raise ManifestError("settings: an object")
    for name, spec in settings.items():
        _check_setting(name, spec)
    return Manifest(ident, data["name"], data["version"], kind, folder, entry, render_version, settings)


def _numbers() -> str:
    return ", ".join(str(n) for n in sorted(SUPPORTED_API))


def _check_setting(name: str, spec: Any) -> None:
    if not isinstance(spec, dict) or spec.get("type") not in _SETTING_TYPES:
        raise ManifestError(f"settings.{name}: type is one of {', '.join(_SETTING_TYPES)}")
    if spec["type"] == "choice" and not (isinstance(spec.get("choices"), list) and spec["choices"]):
        raise ManifestError(f"settings.{name}: choices is a list")
    if not _fits(spec, spec.get("default")):
        raise ManifestError(f"settings.{name}: default does not fit its type")


def _fits(spec: dict, value: Any) -> bool:
    if isinstance(value, bool) != (spec["type"] == "switch"):  # bool is an int in Python
        return False
    if not isinstance(value, _SETTING_TYPES[spec["type"]]):
        return False
    if spec["type"] == "choice":
        return value in spec["choices"]
    if spec["type"] == "number":
        return spec.get("min", value) <= value <= spec.get("max", value)
    return True


def settings_for(manifest: Manifest, project_values: Any) -> dict:
    """The add-on's settings for a project: a bad or unknown value from the project is ignored."""
    given = project_values if isinstance(project_values, dict) else {}
    return {
        name: given[name] if name in given and _fits(spec, given[name]) else spec["default"]
        for name, spec in manifest.settings.items()
    }
