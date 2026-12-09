"""Add-ons found on this computer. See docs/ADDON_PLAN.md."""

import os
import time
from pathlib import Path

from services.addons.registry import Found, scan

BUILTIN_DIR = Path(__file__).parent / "builtin"


def user_dir() -> Path:
    override = os.environ.get("NAVIVI_ADDONS_DIR")
    return Path(override) if override else Path.home() / "Documents" / "Navivi" / "Addons"


RECHECK_SECONDS = 0.5  # how long a scan is trusted without even a stat; tests set it to 0
_scans: dict[tuple[Path, Path], tuple[tuple, Found, float]] = {}  # (builtin, user) -> (signature, scan, checked at)


def _signature(roots: tuple[Path, ...]) -> tuple:
    """One stat per add-on folder: enough to see an add-on added, removed or its addon.json edited."""
    signature = []
    for root in roots:
        try:
            folders = sorted(p for p in root.iterdir() if p.is_dir())
        except OSError:
            signature.append((str(root), None))
            continue
        for folder in folders:
            try:
                stat = (folder / "addon.json").stat()
                signature.append((str(folder), stat.st_mtime_ns, stat.st_size))
            except OSError:
                signature.append((str(folder), None))
    return tuple(signature)


def found() -> Found:
    """Rescans only when the signature of the add-on folders changed, so a lookup per card costs a few stats.
    shortcut: files other than addon.json are not watched (they are never read here); an add-on's own files are
    read fresh by whoever uses them."""
    roots = (BUILTIN_DIR, user_dir())
    now = time.monotonic()
    cached = _scans.get(roots)
    if cached is not None and now - cached[2] < RECHECK_SECONDS:  # storyboards are asked for per card and frame
        return cached[1]
    signature = _signature(roots)
    if cached is None or cached[0] != signature:
        cached = (signature, scan(roots[0], [roots[1]]), now)
    _scans[roots] = (cached[0], cached[1], now)
    return cached[1]


def data_folders(kind: str) -> dict[str, Path]:
    """id -> folder of every found add-on of this data kind ("theme", "card-style")."""
    return {m.id: m.folder for m in found().addons.values() if m.kind == kind}
