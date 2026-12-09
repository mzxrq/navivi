"""Photo effects through the add-on registry (docs/ADDON_PLAN.md Phase 2.4): the preset "addon:<id>"."""

import json
import sys

import pytest

pytestmark = pytest.mark.usefixtures("no_built_ins")

from services.addons import loader
from services.cli.addon_commands import addons_list
from services.vdoprocessing import clips
from services.vdoprocessing.camera_pan import normalize_camera_pan
from services.vdoprocessing.img2vdo import AttractionVideoGenerator
from services.vdoprocessing.videopipeline.attraction_step import needs_wan
from tests.addons.test_manifest import make

SLOW = """
class Slow:
    def render(self, photo, seconds, out, ctx):
        out.write_bytes(b"clip:" + photo.read_bytes() + b":%d" % int(seconds))
        return out


class Messy:
    def render(self, photo, seconds, out, ctx):
        (ctx.work_dir / "frames").mkdir()
        (ctx.work_dir / "frames" / "0.png").write_bytes(b"x")
        out.write_bytes(b"clip")
        return out


class Broken:
    def render(self, photo, seconds, out, ctx):
        raise RuntimeError("boom")
"""


@pytest.fixture
def home(tmp_path, monkeypatch):
    folder = tmp_path / "Addons"
    folder.mkdir()
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(folder))
    yield folder
    for name in [n for n in sys.modules if n.startswith("navivi_addon_")]:
        del sys.modules[name]


def _slow(home, entry="main:Slow", render_version=1, enable=True):
    folder = make(home, "slow-zoom", {"id": "slow-zoom", "name": "Slow zoom", "version": "1.0.0", "api": 1,
                                      "kind": "clip-effect", "entry": entry, "renderVersion": render_version})
    (folder / "main.py").write_text(SLOW, encoding="utf-8")
    if enable:
        (home / loader.ENABLED_FILE).write_text(json.dumps({"enabled": ["slow-zoom"]}), encoding="utf-8")


def _request(tmp_path, preset="addon:slow-zoom"):
    photo = tmp_path / "p.jpg"
    photo.write_bytes(b"PHOTO")
    return clips.Request(str(photo), str(tmp_path / "out.mp4"), 4.0, preset)


def test_the_addon_preset_keeps_its_hyphens_and_other_presets_are_unchanged():
    assert normalize_camera_pan("Addon:Slow-Zoom") == "addon:slow-zoom"
    assert normalize_camera_pan("Pan-Right") == "panright"


def test_an_enabled_effect_makes_the_clip_and_clears_its_work_folder(home, tmp_path):
    _slow(home)
    request = _request(tmp_path)
    assert clips.render(request) == request.out
    assert (tmp_path / "out.mp4").read_bytes() == b"clip:PHOTO:4"
    assert not (tmp_path / ".slow-zoom-work").exists()


def test_an_effect_that_leaves_a_subfolder_still_gives_its_clip(home, tmp_path):
    _slow(home, entry="main:Messy")
    request = _request(tmp_path)
    assert clips.render(request) == request.out
    assert not (tmp_path / ".slow-zoom-work").exists()


def test_a_missing_disabled_or_broken_effect_gives_no_clip_never_another_move(home, tmp_path):
    assert clips.render(_request(tmp_path)) is None  # not installed
    _slow(home, enable=False)
    assert clips.render(_request(tmp_path)) is None  # installed, not enabled
    (home / loader.ENABLED_FILE).write_text('{"enabled": ["slow-zoom"]}', encoding="utf-8")
    (home / "slow-zoom" / "addon.json").write_text(
        json.dumps({"id": "slow-zoom", "name": "S", "version": "1.0.0", "api": 1, "kind": "clip-effect",
                    "entry": "main:Broken"}), encoding="utf-8")
    assert clips.render(_request(tmp_path)) is None


def test_the_clip_key_follows_the_effect_version_and_not_the_cpu_setting(home, tmp_path):
    _slow(home, render_version=1)
    photo = tmp_path / "p.jpg"
    photo.write_bytes(b"PHOTO")
    one = AttractionVideoGenerator._clip_key(str(photo), "addon:slow-zoom")
    (home / "slow-zoom" / "addon.json").write_text(
        json.dumps({"id": "slow-zoom", "name": "S", "version": "1.0.0", "api": 1, "kind": "clip-effect",
                    "entry": "main:Slow", "renderVersion": 2}), encoding="utf-8")
    assert AttractionVideoGenerator._clip_key(str(photo), "addon:slow-zoom") != one


def test_an_effect_photo_never_starts_comfyui():
    assert needs_wan([{"popup_image": ["a.jpg"], "imagePans": ["addon:slow-zoom"]}]) is False


def test_addons_list_says_which_code_addons_are_enabled(home):
    _slow(home, enable=False)
    assert [a["enabled"] for a in addons_list({})["addons"]] == [False]
    (home / loader.ENABLED_FILE).write_text('{"enabled": ["slow-zoom"]}', encoding="utf-8")
    assert [a["enabled"] for a in addons_list({})["addons"]] == [True]
