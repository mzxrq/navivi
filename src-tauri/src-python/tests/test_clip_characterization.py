"""Pins what the attraction clip code does before img2vdo.py is split by effect (docs/ADDON_PLAN.md Phase 2.3).

Two tables, both golden files so a change is a visible diff:
- clip_keys.json: `_clip_key` of every preset under every generator / zoom style. The key names a kept raw clip on
  disk; a changed key throws every project's clips away and re-renders them on the GPU.
- clip_dispatch.json: which effect makes the clip for each preset, project setting and per-photo tick.

The split is a pure refactor: both files must come out byte-identical. Only `_STUBS` below may need to follow a
renamed method; if a golden itself must change, stop and ask. Rewrite with NAVIVI_UPDATE_GOLDENS=1 on purpose only.
"""

import itertools
import json
from importlib import import_module

import pytest

from services import tuning
from services.vdoprocessing.img2vdo import AttractionVideoGenerator
from tests.golden import check_text

PRESETS = ["", "none", "panright", "panleft", "panup", "pandown", "zoomin", "zoomout", "walkin", "walkback",
           "walkthrough", "walkai", "somethingelse", "Pan-Right", "zoom_in"]
ZOOM_STYLES = ["ltxv", "dolly", "jumpcut"]
GENERATORS = ["chain", "shots", "parallax"]
# services/vdoprocessing/clips/<module> -> the name the dispatch table records (before the split these were the
# AttractionVideoGenerator methods _still_clip, _parallax_clip, _jump_cut_clip, _ltx_clip, _shots_clip, _wan_clip).
_STUBS = {"still": "still", "parallax": "parallax", "jump_cut": "jump_cut", "ltx": "ltx", "shots": "shots",
          "wan": "wan"}


def _zoom_style(monkeypatch, style):
    zoom = ("zoomin", "zoomout")
    monkeypatch.setattr(tuning, "ATTRACTION_ZOOM_STYLE", style)
    monkeypatch.setattr(tuning, "ATTRACTION_LTX_PRESETS",
                        ("panright", "panleft", "panup", "pandown", "walkin", "walkback") + (zoom if style == "ltxv" else ()))
    monkeypatch.setattr(tuning, "ATTRACTION_JUMP_CUT_PRESETS", () if style == "ltxv" else zoom)


def test_the_clip_key_of_every_preset_is_unchanged(tmp_path, monkeypatch):
    photo = tmp_path / "photo.jpg"
    photo.write_bytes(b"the same photo every time")
    table = {}
    for style, generator, preset in itertools.product(ZOOM_STYLES, GENERATORS, PRESETS):
        _zoom_style(monkeypatch, style)
        monkeypatch.setattr(tuning, "ATTRACTION_GENERATOR", generator)
        table[f"{style}|{generator}|{preset}"] = AttractionVideoGenerator._clip_key(str(photo), preset)
    check_text("clip_keys.json", json.dumps(table, indent=1, sort_keys=True) + "\n")


class _Config:
    def __init__(self, engine):
        self.engine = engine

    def get_settings(self):
        return {"photo_clip_engine": self.engine} if self.engine else {}


@pytest.mark.parametrize("zoom_style", ZOOM_STYLES)
def test_the_effect_chosen_for_each_preset_is_unchanged(zoom_style, monkeypatch):
    _zoom_style(monkeypatch, zoom_style)
    called = []
    for module, name in _STUBS.items():
        monkeypatch.setattr(import_module(f"services.vdoprocessing.clips.{module}"), "render",
                            lambda request, _name=name: called.append(_name) or _name)
    table = {}
    for engine, ai, generator, preset in itertools.product(["", "ai", "cpu"], [None, True, False], GENERATORS, PRESETS):
        monkeypatch.setattr(tuning, "ATTRACTION_GENERATOR", generator)
        maker = AttractionVideoGenerator.__new__(AttractionVideoGenerator)
        maker.config = _Config(engine)
        called.clear()
        result = maker._generate_single_clip_here("photo.jpg", preset, 5.0, "out.mp4", "a place", ai)
        table[f"{engine or 'unset'}|ai={ai}|{generator}|{preset}"] = [result, list(called)]
    golden = f"clip_dispatch_{zoom_style}.json"
    check_text(golden, json.dumps(table, indent=1, sort_keys=True) + "\n")
