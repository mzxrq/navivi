"""The built-in GPS reader listed as an importer add-on (phase 7 plan, 7.4b)."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from services import addons
from services.addon_sdk import Importer
from services.addons import loader, tools
from services.gpsparser import stays
from services.gpsparser.gpsparser import GPSParser
from tests.addons.test_manifest import make

REAL_BUILTIN = Path(addons.__file__).parent / "builtin"
TRACK_CSV = """latitude,longitude,height,date,time
35.0,139.0,5,2026/01/01,00:00:00
35.001,139.0,7,2026/01/01,00:01:00
"""


def _importer(monkeypatch):
    monkeypatch.setattr(addons, "BUILTIN_DIR", REAL_BUILTIN)
    return loader.load(addons.found().addons["gps-files"])()


def test_it_is_an_importer_for_every_format_the_parser_reads(monkeypatch):
    importer = _importer(monkeypatch)
    assert isinstance(importer, Importer)
    assert set(importer.extensions) == set(GPSParser.EXTENSION_TO_FORMAT)


def test_it_reads_a_file_with_the_programme_the_context_gives(monkeypatch, tmp_path):
    """GPSBabel is faked at the process call, as CI has none: its CSV for the track, its unicsv for the named places."""
    programmes = []

    def convert(parser, command, input_file):
        programmes.append(command[0])
        Path(command[-1]).write_text(TRACK_CSV, encoding="utf-8")

    def places(command, **kwargs):
        programmes.append(command[0])
        return SimpleNamespace(returncode=0, stdout="latitude,longitude,name\n35.0,139.0,Station\n")

    monkeypatch.setattr(GPSParser, "_run_gpsbabel", convert)
    monkeypatch.setattr(stays.subprocess, "run", places)
    file = tmp_path / "walk.gpx"
    file.write_text("<gpx/>", encoding="utf-8")
    shipped = tmp_path / "gpsbabel.exe"

    track = _importer(monkeypatch).read(file, SimpleNamespace(tool=lambda name: shipped))
    assert programmes == [str(shipped), str(shipped)]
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
