"""The built-in GPS reader listed as an importer add-on (phase 7 plan, 7.4b)."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from services import addons
from services.addon_sdk import Importer
from services.addons import loader, tools
from services.gpsparser.gpsparser import GPSParser
from tests.addons.test_manifest import make

REAL_BUILTIN = Path(addons.__file__).parent / "builtin"
GPX = """<?xml version="1.0"?>
<gpx version="1.1" creator="t" xmlns="http://www.topografix.com/GPX/1/1">
 <wpt lat="35.0" lon="139.0"><name>Station</name></wpt>
 <trk><trkseg>
  <trkpt lat="35.0" lon="139.0"><ele>5</ele><time>2026-01-01T00:00:00Z</time></trkpt>
  <trkpt lat="35.001" lon="139.0"><ele>7</ele><time>2026-01-01T00:01:00Z</time></trkpt>
 </trkseg></trk>
</gpx>
"""


def _importer(monkeypatch):
    monkeypatch.setattr(addons, "BUILTIN_DIR", REAL_BUILTIN)
    return loader.load(addons.found().addons["gps-files"])()


def test_it_is_an_importer_for_every_format_the_parser_reads(monkeypatch):
    importer = _importer(monkeypatch)
    assert isinstance(importer, Importer)
    assert set(importer.extensions) == set(GPSParser.EXTENSION_TO_FORMAT)


@pytest.mark.skipif(tools.tool("gpsbabel") is None, reason="GPSBabel is not installed")
def test_it_reads_a_gpx_file_with_the_programme_the_context_gives(monkeypatch, tmp_path):
    file = tmp_path / "walk.gpx"
    file.write_text(GPX, encoding="utf-8")
    track = _importer(monkeypatch).read(file, SimpleNamespace(tool=tools.tool))
    assert [(p[0], p[1], p[2]) for p in track.points] == [(35.0, 139.0, 5.0), (35.001, 139.0, 7.0)]
    assert track.points[0][3].startswith("2026-01-01T00:00:00")
    assert [w["name"] for w in track.waypoints] == ["Station"]


def test_without_the_programme_it_says_so(monkeypatch, tmp_path):
    with pytest.raises(FileNotFoundError, match="GPSBabel"):
        _importer(monkeypatch).read(tmp_path / "walk.gpx", SimpleNamespace(tool=lambda name: None))


def test_only_listed_programmes_can_be_asked_for():
    assert tools.tool("cmd") is None and tools.tool("../gpsbabel") is None


def test_a_user_folder_cannot_take_over_the_reader(monkeypatch, tmp_path):
    monkeypatch.setattr(addons, "BUILTIN_DIR", REAL_BUILTIN)
    home = tmp_path / "Addons"
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(home))
    folder = make(home, "gps-files", {"id": "gps-files", "name": "G", "version": "1.0.0", "api": 1,
                                      "kind": "importer", "entry": "main:Other"})
    found = addons.found()
    assert str(folder) in found.problems and found.addons["gps-files"].folder == REAL_BUILTIN / "gps-files"
