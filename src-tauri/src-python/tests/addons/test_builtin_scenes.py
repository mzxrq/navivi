"""Legs as a built-in add-on (docs/ADDON_PLAN.md, "blank app" step 2): the pipeline gets it through the registry."""

from pathlib import Path

import pytest

from services import addons
from services.cli import addon_commands
from services.vdoprocessing.videopipeline import pipeline, scenes
from tests.addons.test_manifest import make


@pytest.fixture(autouse=True)
def builtins(monkeypatch, tmp_path):
    monkeypatch.setattr(addons, "BUILTIN_DIR", Path(addons.__file__).parent / "builtin")  # conftest hides them
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path))


def test_legs_is_listed_as_a_built_in_scene_that_needs_no_enabling():
    legs = next(a for a in addon_commands.run_addon_action("addons_list", {})["addons"] if a["id"] == "legs")
    assert (legs["kind"], legs["builtin"], legs["runsCode"], legs["enabled"]) == ("scene", True, True, True)


def test_the_pipeline_makes_its_legs_through_the_registry():
    assert type(scenes.builtin_scene("legs")) is scenes.LegsScene
    assert "LegsScene" not in vars(pipeline), "pipeline.py must not import the class directly"


def test_a_user_add_on_with_the_same_id_does_not_replace_the_legs(tmp_path):
    folder = make(tmp_path, "legs", {"id": "legs", "name": "Mine", "version": "1.0.0", "api": 1, "kind": "scene", "entry": "main:Mine"})
    (folder / "main.py").write_text("class Mine:\n    plan = render = lambda *a: None\n", encoding="utf-8")
    assert type(scenes.builtin_scene("legs")) is scenes.LegsScene


def test_a_missing_scene_stops_the_render_with_its_name(monkeypatch):
    monkeypatch.setattr(addons, "BUILTIN_DIR", Path("nowhere"))
    with pytest.raises(RuntimeError, match="'legs' scene is missing"):
        scenes.builtin_scene("legs")
