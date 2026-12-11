"""Themes and card styles found through the add-on registry (docs/ADDON_PLAN.md Phase 1.3)."""

import json
import shutil
from pathlib import Path

import pytest

from services import video_text
from services.hudtheme import cards, layout, model, styles
from tests.addons.test_manifest import make

JA = video_text.labels_for("ja")


@pytest.fixture
def addons_dir(tmp_path, monkeypatch):
    folder = tmp_path / "Addons"
    folder.mkdir()
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(folder))
    monkeypatch.setenv("NAVIVI_STYLES_DIR", str(tmp_path / "Styles"))
    return folder


def _theme_addon(root, ident="harbor"):
    folder = make(root, ident, {"id": ident, "name": "Harbor", "version": "1.0.0", "api": 1, "kind": "theme"})
    for part in (Path(__file__).resolve().parents[4] / "addons" / "sea").iterdir():
        if part.name != "addon.json":
            shutil.copy(part, folder / part.name)
    return folder


def _style_addon(root, ident, text):
    folder = make(root, ident, {"id": ident, "name": ident, "version": "1.0.0", "api": 1, "kind": "card-style"})
    (folder / "title").mkdir()
    (folder / "title" / "ribbon.html").write_text(text, encoding="utf-8")
    return folder


def _title(style="default"):
    return cards.title_card(model.load_theme("sea"), "友ヶ島", True, "a", "a", JA, style=style).html


def test_a_theme_addon_is_listed_and_loads_without_an_app_edit(addons_dir):
    assert "harbor" not in model.theme_ids()
    folder = _theme_addon(addons_dir)

    assert "harbor" in model.theme_ids() and "sea" in model.theme_ids()
    assert model.load_theme("harbor")["id"] == "harbor"
    assert model.resolve_theme("harbor", [], 0.0) == "harbor"

    theme = json.loads((folder / "theme.json").read_text(encoding="utf-8"))
    theme["colors"]["paper"] = "#123456"
    (folder / "theme.json").write_text(json.dumps(theme), encoding="utf-8")
    assert model.load_theme("harbor")["paper"] == "#123456"


def test_a_theme_addon_with_a_builtin_id_replaces_it(addons_dir):
    folder = _theme_addon(addons_dir, "sea")
    theme = json.loads((folder / "theme.json").read_text(encoding="utf-8"))
    theme["colors"]["paper"] = "#654321"
    (folder / "theme.json").write_text(json.dumps(theme), encoding="utf-8")

    assert model.load_theme("sea")["paper"] == "#654321"


def test_a_theme_addon_with_no_theme_json_is_not_a_theme(addons_dir):
    make(addons_dir, "empty", {"id": "empty", "name": "E", "version": "1", "api": 1, "kind": "theme"})
    assert "empty" not in model.theme_ids()


def test_a_card_style_addon_beats_styles_and_builtin(addons_dir, tmp_path):
    _style_addon(addons_dir, "ribbons", '<div class="card a">{{ title }}</div>')
    (tmp_path / "Styles" / "title").mkdir(parents=True)
    (tmp_path / "Styles" / "title" / "ribbon.html").write_text('<div class="card s">{{ title }}</div>', encoding="utf-8")

    assert "ribbon" in styles.available("title")
    assert _title("ribbon") == '<div class="card a">友ヶ島</div>'


def test_styles_beats_the_built_in_designs_and_an_addon_beats_styles(addons_dir, tmp_path):
    (tmp_path / "Styles" / "title").mkdir(parents=True)
    (tmp_path / "Styles" / "title" / "default.html").write_text('<div class="card s">{{ title }}</div>', encoding="utf-8")
    assert _title() == '<div class="card s">友ヶ島</div>'

    folder = _style_addon(addons_dir, "ribbons", "")
    (folder / "title" / "default.html").write_text('<div class="card a">{{ title }}</div>', encoding="utf-8")
    assert _title() == '<div class="card a">友ヶ島</div>'


def test_a_card_style_addon_is_filled_in_the_sandbox(addons_dir):
    _style_addon(addons_dir, "evil", '<div class="card">{{ "".__class__.__mro__ }}</div>')
    html = _title("ribbon")
    assert "__mro__" not in html and html == _title()  # the sandbox refused it: the built-in default was drawn


def test_an_addon_changes_the_fingerprint_and_none_leaves_it_alone(addons_dir, tmp_path):
    (tmp_path / "hud.json").write_text('{"theme": "sea"}', encoding="utf-8")
    before = layout.fingerprint(tmp_path)

    folder = _style_addon(addons_dir, "ribbons", '<div class="card a">{{ title }}</div>')
    with_addon = layout.fingerprint(tmp_path)
    (folder / "addon.json").write_text(
        json.dumps({"id": "ribbons", "name": "r", "version": "1", "api": 1, "kind": "card-style", "renderVersion": 2}),
        encoding="utf-8")

    assert with_addon != before and layout.fingerprint(tmp_path) != with_addon
    shutil.rmtree(folder)
    assert layout.fingerprint(tmp_path) == before


def _with_font(folder, value):
    data = json.loads((folder / "theme.json").read_text(encoding="utf-8"))
    (folder / "theme.json").write_text(json.dumps({**data, "font": value}), encoding="utf-8")


def test_a_theme_font_reaches_its_cards(addons_dir):
    folder = _theme_addon(addons_dir)
    (folder / "fonts").mkdir()
    shutil.copy(Path(__file__).parents[2] / "assets/fonts/LINESeedJP-Bold.ttf", folder / "fonts/own.ttf")
    _with_font(folder, "fonts/own.ttf")
    theme = model.load_theme("harbor")
    assert theme["font"] == str((folder / "fonts/own.ttf").resolve())
    assert cards.place_card(theme, "1", "Kada").font == theme["font"]


@pytest.mark.parametrize("value", ["../outside.ttf", "fonts/missing.ttf", "theme.json", 5])
def test_a_bad_theme_font_is_ignored(addons_dir, value):
    _with_font(_theme_addon(addons_dir), value)
    (addons_dir / "outside.ttf").write_bytes(b"x")
    assert model.load_theme("harbor")["font"] == ""
