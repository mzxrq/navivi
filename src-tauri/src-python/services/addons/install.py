"""Unpacks a .nvaddon (a zip) into the user's add-on folder, and removes one. Nothing is imported or run.

The archive is untrusted (docs/ADDON_PLAN.md section 5, rule 3): every name is checked before anything is written,
and the bytes are counted as they are copied, because the sizes a zip declares can lie."""

from __future__ import annotations

import re
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Callable

from services.addons.manifest import Manifest, ManifestError, read_manifest

MAX_BYTES = 200 * 1024 * 1024
MAX_FILES = 2000
_RESERVED = re.compile(r"(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?", re.IGNORECASE)  # Windows device names
_BAD_CHARS = re.compile(r'[\x00-\x1f<>:"|?*]')  # ":" also opens an NTFS alternate data stream


def install(archive: Path, addons_dir: Path, allow_code: bool = False, taken: frozenset = frozenset(),
            expect_id: str | None = None, prepare: Callable[[Manifest], None] | None = None) -> Manifest:
    """Installs `archive`; an add-on of the same id is replaced only after the new one has been checked.
    One that runs code (a voice, a scene...) is refused unless `allow_code`: the app asks the user first, and refused
    when its id is in `taken` (a built-in or other code add-on the registry would reject it for, so it never loads).
    With `expect_id`, an archive holding any other id is refused. `prepare` runs on the checked add-on before anything
    is replaced: if it raises, the installed version stays."""
    addons_dir.mkdir(parents=True, exist_ok=True)
    try:
        bundle = zipfile.ZipFile(archive)
    except (OSError, zipfile.BadZipFile) as error:
        raise ManifestError(f"the add-on cannot be opened: {error}") from None
    with bundle, tempfile.TemporaryDirectory(dir=addons_dir, prefix=".staging-") as staging:
        members = [m for m in bundle.infolist() if not m.is_dir()]
        if len(bundle.infolist()) > MAX_FILES or sum(m.file_size for m in members) > MAX_BYTES:
            raise ManifestError("the add-on is too large")
        _check_names(bundle.infolist())
        unpacked = Path(staging) / "addon"
        _extract(bundle, members, unpacked)
        manifest = read_manifest(unpacked)
        if expect_id is not None and manifest.id != expect_id:
            raise ManifestError(f"{expect_id}: the file holds another add-on ({manifest.id})")
        if manifest.runs_code and not allow_code:
            raise ManifestError(f"{manifest.id}: this add-on runs code on this computer and needs the user's confirmation")
        if manifest.runs_code and manifest.id in taken:
            raise ManifestError(f"{manifest.id}: this id is already used by another add-on")
        if prepare is not None:
            prepare(manifest)
        target = addons_dir / manifest.id
        old = Path(staging) / "old"
        if target.exists():
            shutil.move(str(target), str(old))
        try:
            shutil.move(str(unpacked), str(target))
        except OSError:
            if old.exists():
                shutil.move(str(old), str(target))  # the installed one stays
            raise
    return read_manifest(target)


def remove(addon_id: str, addons_dir: Path, found) -> None:
    """Deletes an installed add-on's folder. Only a folder directly inside `addons_dir` that holds a valid add-on
    of this id: never a built-in one, never a path made from the argument."""
    manifest = found.addons.get(addon_id)
    if manifest is None or manifest.folder.parent.resolve() != addons_dir.resolve() or manifest.folder.is_symlink():
        raise ManifestError(f"{addon_id}: no installed add-on of this id")
    shutil.rmtree(manifest.folder)


def _check_names(members: list[zipfile.ZipInfo]) -> None:
    seen: set[str] = set()
    for member in members:
        name = member.filename.replace("\\", "/")
        path = PurePosixPath(name)
        parts = [p for p in path.parts if p not in ("", ".")]
        if (path.is_absolute() or not parts or ".." in parts or _BAD_CHARS.search(name)
                or any(_RESERVED.fullmatch(p) or p != p.rstrip(" .") for p in parts)):
            raise ManifestError(f"unsafe path in the add-on: {member.filename}")
        if stat.S_ISLNK(member.external_attr >> 16):
            raise ManifestError(f"links are not allowed: {member.filename}")
        key = "/".join(parts).lower()  # Windows and macOS treat names that differ only by case as one file
        if key in seen:
            raise ManifestError(f"two files with one name in the add-on: {member.filename}")
        seen.add(key)


def _extract(bundle: zipfile.ZipFile, members: list[zipfile.ZipInfo], into: Path) -> None:
    into.mkdir(parents=True)
    total = 0
    for member in members:
        target = into.joinpath(*(p for p in PurePosixPath(member.filename.replace("\\", "/")).parts if p not in ("", ".")))
        target.parent.mkdir(parents=True, exist_ok=True)
        with bundle.open(member) as source, open(target, "wb") as out:
            while chunk := source.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_BYTES:
                    raise ManifestError("the add-on is too large")
                out.write(chunk)
