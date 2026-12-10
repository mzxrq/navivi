"""The built-in photo effects listed as add-ons (docs/superpowers/plans/2026-12-09-addon-phase7-builtins.md, 7.3b)."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from services import addons
from services.addon_sdk import ClipEffect
from services.addons import loader, packaged
from services.addons.manifest import read_manifest, settings_for
from services.vdoprocessing import clips
from services.vdoprocessing.img2vdo import AttractionVideoGenerator
from services.vdoprocessing.videopipeline.attraction_step import needs_wan
from tests.addons.test_manifest import make
from tests.voice_packages import PACKAGES, package

REAL_BUILTIN = Path(addons.__file__).parent / "builtin"


def test_the_still_effect_is_listed_and_makes_its_clip(monkeypatch, tmp_path):
    monkeypatch.setattr(addons, "BUILTIN_DIR", REAL_BUILTIN)
    effect = loader.load(addons.found().addons["still"])()
    assert isinstance(effect, ClipEffect)

    asked = []
    monkeypatch.setattr(clips.still, "render", lambda request: asked.append(request) or request.out)
    out = tmp_path / "out.mp4"
    assert effect.render(Path("p.jpg"), 3.0, out, None) == out
    assert (asked[0].photo, asked[0].out, asked[0].normalized) == ("p.jpg", str(out), "none")


def test_the_3d_move_effect_takes_its_camera_move_from_its_settings(monkeypatch, tmp_path):
    monkeypatch.setattr(addons, "BUILTIN_DIR", REAL_BUILTIN)
    manifest = addons.found().addons["parallax"]
    effect = loader.load(manifest)()
    assert isinstance(effect, ClipEffect)
    assert settings_for(manifest, None) == {"move": "zoomin"}

    asked = []
    monkeypatch.setattr(clips.parallax, "make", lambda *args: asked.append(args) or args[1])
    out = tmp_path / "out.mp4"
    context = SimpleNamespace(settings=settings_for(manifest, {"move": "walkin"}))
    assert effect.render(Path("p.jpg"), 3.0, out, context) == out
    assert asked == [("p.jpg", str(out), 3.0, "walkin")]


@pytest.mark.parametrize("effect_id", ["ltx", "wan"])
def test_a_gpu_effect_package_passes_its_camera_move_on(monkeypatch, tmp_path, effect_id):
    cls = package(effect_id)
    effect = cls()
    assert isinstance(effect, ClipEffect)
    manifest = read_manifest(PACKAGES / effect_id)

    asked = []
    monkeypatch.setattr(cls, "generate", staticmethod(lambda *args: asked.append(args) or args[1]))
    out = tmp_path / "out.mp4"
    context = SimpleNamespace(settings=settings_for(manifest, {"move": "panleft"}))
    assert effect.render(Path("p.jpg"), 3.0, out, context) == out
    assert "panleft" in asked[0] and 3.0 in asked[0]


def test_a_move_without_its_package_is_a_cpu_clip_with_its_own_key(monkeypatch):
    stop = [{"popup_image": "p.jpg", "popup_prompt": "pan-left"}]
    assert not clips.package_missing("panleft") and needs_wan(stop)
    monkeypatch.setattr(packaged, "installed", lambda _id: None)
    assert clips.package_missing("panleft") and not needs_wan(stop)
    assert not clips.package_missing("none")


@pytest.mark.parametrize("effect_id", ["still", "parallax"])
def test_a_user_folder_cannot_take_over_a_built_in_effect_or_change_a_saved_clips_key(monkeypatch, tmp_path, effect_id):
    photo = tmp_path / "p.jpg"
    photo.write_bytes(b"PHOTO")
    before = AttractionVideoGenerator._clip_key(str(photo), "none")  # code built-ins hidden, as in the golden
    monkeypatch.setattr(addons, "BUILTIN_DIR", REAL_BUILTIN)
    home = tmp_path / "Addons"
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(home))
    folder = make(home, effect_id, {"id": effect_id, "name": "S", "version": "1.0.0", "api": 1, "kind": "clip-effect",
                                  "entry": "main:Other"})

    found = addons.found()
    assert str(folder) in found.problems and found.addons[effect_id].folder == REAL_BUILTIN / effect_id
    assert AttractionVideoGenerator._clip_key(str(photo), "none") == before
