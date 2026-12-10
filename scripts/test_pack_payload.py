import json
import tarfile

import pytest

import pack_payload
from pack_payload import pack


def test_the_manifest_comes_first_and_lists_what_follows(tmp_path):
    stage = tmp_path / "stage"
    for name, text in {"navivi.exe": "app", "tools/ffmpeg/bin/ffmpeg.exe": "ff", "tools/ffmpeg/bin/ffprobe.exe": "fp",
                       "src-python/声.txt": "voice"}.items():
        (stage / name).parent.mkdir(parents=True, exist_ok=True)
        (stage / name).write_bytes(text.encode())
    (stage / ".navivi-install.json").write_text(json.dumps({"name": "Navivi", "version": "1.0.0", "exe": "navivi.exe"}))

    pack(stage, tmp_path / "payload.txz")

    with tarfile.open(tmp_path / "payload.txz", "r:xz") as tar:
        members = tar.getmembers()
        manifest = json.load(tar.extractfile(members[0]))
    names = [m.name + ("/" if m.isdir() else "") for m in members[1:]]
    assert members[0].name == ".navivi-install.json"
    assert manifest["files"] == names and manifest["size"] == 3 + 2 + 2 + 5
    assert (manifest["version"], names[0]) == ("1.0.0", "tools/")
    assert names.index("tools/ffmpeg/bin/ffprobe.exe") == names.index("tools/ffmpeg/bin/ffmpeg.exe") + 1
    assert "src-python/声.txt" in names


def test_it_stops_when_ffprobe_is_too_far_behind_ffmpeg_to_share_storage(tmp_path, monkeypatch):
    stage = tmp_path / "stage"
    bin_dir = stage / "tools/ffmpeg/bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "ffmpeg.exe").write_bytes(bytes(8192))
    (bin_dir / "ffprobe.exe").write_bytes(bytes(8192))
    (stage / ".navivi-install.json").write_text("{}")
    monkeypatch.setitem(pack_payload.FILTERS[0], "dict_size", 4096)

    with pytest.raises(SystemExit, match="ffprobe"):
        pack(stage, tmp_path / "payload.txz")
