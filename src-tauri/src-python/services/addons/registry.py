# Notes: .agents/pymap/services/addons/registry.md
"""Finds add-ons on disk. Reading only: nothing here imports an add-on's code."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from services.addons.manifest import Manifest, ManifestError, read_manifest


@dataclass(frozen=True)
class Found:
    addons: dict[str, Manifest]
    problems: dict[str, str]  # folder -> why it was not loaded


def scan(builtin: Path, user: Iterable[Path] = ()) -> Found:
    addons: dict[str, Manifest] = {}
    problems: dict[str, str] = {}
    builtin_ids: set[str] = set()
    for root, is_user in [(builtin, False), *((path, True) for path in user)]:
        if not root.is_dir():
            continue
        for folder in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")):  # ".staging-…"
            try:
                manifest = read_manifest(folder)
                existing = addons.get(manifest.id)
                if existing and not (is_user and existing.id in builtin_ids and not existing.runs_code
                                     and not manifest.runs_code):
                    raise ManifestError(f"id '{manifest.id}' is already used")
            except ManifestError as error:
                problems[str(folder)] = str(error)
                continue
            addons[manifest.id] = manifest
            if not is_user:
                builtin_ids.add(manifest.id)
            else:
                builtin_ids.discard(manifest.id)  # replaced: a later user folder may not replace it again
    return Found(addons, problems)
