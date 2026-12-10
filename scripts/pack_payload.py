"""Packs the setup program's payload:  python scripts/pack_payload.py <stage folder> <out.txz>

One solid tar.xz, so near-identical big files (ffmpeg.exe, ffprobe.exe) are stored once. The first entry is the manifest
(`.navivi-install.json` plus `size` and `files`), so the setup program knows both before unpacking (setup/src/payload.rs)."""

import io
import json
import lzma
import sys
import tarfile
from pathlib import Path

MANIFEST = ".navivi-install.json"
# The two ffmpeg programs only share storage while they are closer together than the dictionary.
FILTERS = [{"id": lzma.FILTER_LZMA2, "preset": 6, "dict_size": 128 * 1024 * 1024}]


def _walk(path: Path):
    if path.is_symlink():
        raise SystemExit(f"{path}: links cannot be packed")
    yield path
    if path.is_dir():
        for child in sorted(path.iterdir()):
            yield from _walk(child)


def _check_twins(entries: list[Path]) -> None:
    gap = None  # bytes from the start of ffmpeg.exe, once it has gone by
    for path in entries:
        if path.name == "ffprobe.exe" and gap is not None and gap > FILTERS[0]["dict_size"]:
            raise SystemExit(f"ffprobe.exe starts {gap} bytes after ffmpeg.exe, beyond the dictionary: "
                             "the setup would be tens of MB larger. Raise dict_size in scripts/pack_payload.py.")
        if path.is_file() and (gap is not None or path.name == "ffmpeg.exe"):
            gap = (gap or 0) + path.stat().st_size


def pack(stage: Path, out: Path) -> None:
    entries = [p for top in ("tools", "navivi.exe", "src-python") if (stage / top).exists() for p in _walk(stage / top)]
    _check_twins(entries)
    manifest = json.loads((stage / MANIFEST).read_text(encoding="utf-8"))
    manifest["size"] = sum(p.stat().st_size for p in entries if p.is_file())
    manifest["files"] = [p.relative_to(stage).as_posix() + ("/" if p.is_dir() else "") for p in entries]
    data = json.dumps(manifest, ensure_ascii=False).encode()
    first = tarfile.TarInfo(MANIFEST)
    first.size = len(data)
    with lzma.open(out, "wb", format=lzma.FORMAT_XZ, filters=FILTERS) as stream, \
            tarfile.open(fileobj=stream, mode="w|", format=tarfile.PAX_FORMAT) as tar:
        tar.addfile(first, io.BytesIO(data))
        for path in entries:
            tar.add(path, path.relative_to(stage).as_posix(), recursive=False)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    pack(Path(sys.argv[1]), Path(sys.argv[2]))
