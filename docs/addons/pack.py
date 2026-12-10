"""Zips an add-on folder into a .nvv.addon:  python docs/addons/pack.py <add-on folder> [output.nvv.addon]

The folder's files go in with addon.json at the top of the archive (the installer requires that). Caches, hidden
files and the add-on's own package files are left out. Check the add-on first with `python main.py addon_check`."""

import sys
import zipfile
from pathlib import Path

EXT = ".nvv.addon"  # the package name; the old ".nvaddon" is still read by convert.py
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".git"}


def pack(folder: Path, out: Path) -> Path:
    if not (folder / "addon.json").is_file():
        raise SystemExit(f"{folder}: no addon.json at the top of the folder")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(folder.rglob("*")):
            parts = path.relative_to(folder).parts
            if path.is_file() and not (SKIP_DIRS & set(parts)) and not path.name.startswith(".") and not path.name.endswith((EXT, ".nvaddon")):
                bundle.write(path, "/".join(parts))
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    source = Path(sys.argv[1]).resolve()
    print(pack(source, Path(sys.argv[2]) if len(sys.argv) > 2 else source.parent / f"{source.name}{EXT}"))
