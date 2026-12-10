"""Converts an add-on to the current package name, .nvv.addon:  python docs/addons/convert.py <file.nvaddon or folder> [output]

A .nvaddon is copied entry by entry into a new .nvv.addon; the old file is kept. A folder is packed as pack.py does.
The installer does the full checks when the file is installed; here only the archive and its addon.json are read."""

import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from pack import EXT, pack  # noqa: E402


def convert(source: Path, out: Path) -> Path:
    if source.is_dir():
        return pack(source, out)
    with zipfile.ZipFile(source) as old:
        names = old.namelist()
        if "addon.json" not in names:
            raise SystemExit(f"{source}: no addon.json at the top of the archive")
        json.loads(old.read("addon.json"))  # shortcut: only checks that it parses; the app checks the rest on install
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new:
            for name in names:
                if not name.endswith("/"):
                    new.writestr(name, old.read(name))
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    source = Path(sys.argv[1]).resolve()
    stem = source.name[:-len(".nvaddon")] if source.name.endswith(".nvaddon") else source.name
    default = source.parent / f"{stem}{EXT}"
    print(convert(source, Path(sys.argv[2]) if len(sys.argv) > 2 else default))
