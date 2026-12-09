"""Banner items from "component" add-ons (docs/addons/component.md)."""

import json

import pytest

from services.cli.scene_commands import run_scene_action
from services.hudtheme import cards, components, layout, model
from tests.addons.test_manifest import make


@pytest.fixture
def addons_dir(tmp_path, monkeypatch):
    folder = tmp_path / "Addons"
    folder.mkdir()
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(folder))
    monkeypatch.setenv("NAVIVI_STYLES_DIR", str(tmp_path / "Styles"))
    return folder


def _component(root, ident="gauge", html='<b style="color:{{ settings.color }}">{{ values.distance_left }}</b>'):
    folder = make(root, ident, {"id": ident, "name": "Gauge", "version": "1.0.0", "api": 1, "kind": "component",
                                "settings": {"color": {"type": "text", "default": "#fff"}}})
    (folder / "component.html").write_text(html, encoding="utf-8")
    (folder / "component.json").write_text(json.dumps({"label": "Gauge", "width": 0.4, "height": 0.6}), encoding="utf-8")
    return folder


def _banner(item):
    return layout.merge({"custom1": {"w": 300, "h": 60, "items": [item]}})["custom1"]


def test_an_installed_component_is_offered_with_its_size_and_settings(addons_dir):
    assert components.available() == []
    _component(addons_dir)

    found = run_scene_action("components_list", {})["components"]

    assert [(c["id"], c["label"], c["width"], c["height"]) for c in found] == [("gauge", "Gauge", 0.4, 0.6)]
    assert found[0]["settings"]["color"]["default"] == "#fff"


def test_a_component_item_is_drawn_with_its_settings_and_the_banners_figures(addons_dir):
    _component(addons_dir)
    entry = _banner({"type": "component:gauge", "x": 0, "y": 0, "w": 1, "h": 1, "settings": {"color": "#f00"}})

    html = cards.custom_card(model.load_theme("sea"), entry, {"counters": {"distance_left": "2.0 km"}}).html

    assert '<b style="color:#f00">2.0 km</b>' in html


def test_a_bad_setting_falls_back_and_a_missing_component_is_left_out(addons_dir):
    _component(addons_dir)
    theme = model.load_theme("sea")
    entry = _banner({"type": "component:gauge", "x": 0, "y": 0, "w": 1, "h": 1, "settings": {"color": 5}})
    assert '<b style="color:#fff">' in cards.custom_card(theme, entry, {"counters": {"distance_left": "x"}}).html

    gone = _banner({"type": "component:nope", "x": 0, "y": 0, "w": 1, "h": 1})
    assert "component" not in cards.custom_card(theme, gone, {}).html  # no crash, just no item


def test_a_broken_component_file_does_not_fail_the_card(addons_dir):
    _component(addons_dir, html="{{ nothing.at.all }}")
    entry = _banner({"type": "component:gauge", "x": 0, "y": 0, "w": 1, "h": 1})

    assert cards.custom_card(model.load_theme("sea"), entry, {}).width == 300


def test_item_types_are_checked_in_the_layout():
    kept = layout.merge({"custom1": {"items": [
        {"type": "component:ok-1", "x": 0, "y": 0, "w": 1, "h": 1},
        {"type": "component:Bad Id", "x": 0, "y": 0, "w": 1, "h": 1},
        {"type": "component:ok", "x": 0, "y": 0, "w": 1, "h": 1, "settings": "no"}]}})["custom1"].items
    assert [i["type"] for i in kept] == ["component:ok-1"]
