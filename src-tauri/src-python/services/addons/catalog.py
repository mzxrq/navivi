"""The online add-on list. Reading and downloading; see docs/ADDON_PLAN.md."""

from __future__ import annotations

import hashlib
import http.client
import json
import re
import urllib.request
from pathlib import Path

from services import addons
from services.addons.install import MAX_BYTES
from services.addons.manifest import _ID, DATA_KINDS, SUPPORTED_API, ManifestError
from services.addons.registry import Found

INDEX_URL = "https://raw.githubusercontent.com/AnpTeam/navivi-addons/main/index.json"
RELEASES = "https://github.com/AnpTeam/navivi-addons/releases/download/"
INDEX_BYTES = 1024 * 1024
TIMEOUT = 10

_KINDS = ("theme", "card-style", "component", "voice", "clip-effect", "storyboard", "language-pack", "helper")
_STORYBOARDS = ("walk", "map", "course")
_SHA256 = re.compile(r"[0-9a-fA-F]{64}")
_DOTTED = re.compile(r"\d+(\.\d+)*", re.ASCII)


def _open(url: str):
    return urllib.request.urlopen(url, timeout=TIMEOUT)


def _valid(e) -> bool:
    if not isinstance(e, dict):
        return False
    ident, kind, name, url = (e.get(k) for k in ("id", "kind", "name", "url"))
    return (isinstance(ident, str) and _ID.fullmatch(ident) is not None
            and isinstance(name, dict) and isinstance(name.get("en"), str)
            and isinstance(e.get("version"), str)
            and type(e.get("api")) is int and e["api"] in SUPPORTED_API
            and kind in _KINDS and (kind != "storyboard" or ident in _STORYBOARDS)
            and isinstance(e.get("sha256"), str) and _SHA256.fullmatch(e["sha256"]) is not None
            and isinstance(url, str) and url.startswith(RELEASES) and not any(c in url for c in ("..", "\\", "%")))


def entries() -> list[dict]:
    """The valid entries of the index, the first of each id."""
    try:
        with _open(INDEX_URL) as reply:
            data = reply.read(INDEX_BYTES + 1)
        if len(data) > INDEX_BYTES:
            raise ValueError("it is too large")
        index = json.loads(data.decode("utf-8-sig"))
        listed = index.get("addons") if isinstance(index, dict) else None
        if not isinstance(listed, list):
            raise ValueError("it holds no list of add-ons")
    except (OSError, ValueError, http.client.HTTPException) as error:  # a cut-off reply is not an OSError
        raise ManifestError(f"the add-on list could not be loaded: {error}") from None
    valid: dict[str, dict] = {}
    for e in listed:
        if _valid(e):
            valid.setdefault(e["id"], e)
    return list(valid.values())


def download(addon_id: str, folder: Path) -> Path:
    """Fetches the listed file of `addon_id` into `folder`; the address and hash come from the index, never the caller."""
    entry = next((e for e in entries() if e["id"] == addon_id), None)
    if entry is None:
        raise ManifestError(f"{addon_id}: not in the add-on list")
    target, digest, size = folder / f"{addon_id}.nvv.addon", hashlib.sha256(), 0
    try:
        with _open(entry["url"]) as reply, open(target, "wb") as out:
            while chunk := reply.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise ManifestError(f"{addon_id}: the add-on is too large")
                digest.update(chunk)
                out.write(chunk)
    except (OSError, http.client.HTTPException) as error:
        raise ManifestError(f"{addon_id}: download failed: {error}") from None
    if digest.hexdigest() != entry["sha256"].lower():
        raise ManifestError(f"{addon_id}: the download does not match the add-on list")
    return target


def _text(table, lang: str) -> str:
    table = table if isinstance(table, dict) else {}
    return next((table[k] for k in (lang, "en") if isinstance(table.get(k), str)), "")


def _newer(offered: str, have: str) -> bool:
    # int() refuses thousands of digits, which would fail the whole listing
    if max(len(offered), len(have)) >= 40 or not (_DOTTED.fullmatch(offered) and _DOTTED.fullmatch(have)):
        return offered != have
    return tuple(map(int, offered.split("."))) > tuple(map(int, have.split(".")))


def listing(found: Found, lang: str) -> list[dict]:
    """What the app shows of the index, each with whether it can be installed or updated here."""
    shown = []
    for e in entries():
        have = found.addons.get(e["id"])
        builtin = have is not None and addons.BUILTIN_DIR in have.folder.parents
        runs_code = e["kind"] not in DATA_KINDS
        if builtin and (have.runs_code or runs_code):  # a user folder may not take over this built-in (registry.scan)
            continue
        if have is None or builtin:
            state = "install"
        else:
            state = "update" if _newer(e["version"], have.version) else "installed"
        shown.append({"id": e["id"], "name": _text(e["name"], lang), "description": _text(e.get("description"), lang),
                      "kind": e["kind"], "version": e["version"], "runsCode": runs_code, "state": state})
    return shown
