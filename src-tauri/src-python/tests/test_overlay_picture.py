"""A banner or text laid over the video in the timeline editor is drawn to a PNG (services/layout_preview.overlay_picture)."""

import json

import pytest
from PIL import Image

from services import layout_preview
from services.hudtheme import render


@pytest.fixture
def drawn(monkeypatch):
    cards = []

    def fake(given, scale):
        cards.append((given[0], scale))
        return [Image.new("RGBA", (round(400 * scale), round(120 * scale)))]

    monkeypatch.setattr(render, "render_cards", fake)
    return cards


def _ask(tmp_path, settings, kind="banner", text="Caution: steep steps"):
    config = tmp_path / "job_config.json"
    config.write_text(json.dumps({"settings": settings}), encoding="utf-8")
    return layout_preview.preview({"job_config": str(config), "overlay": {
        "kind": kind, "items": [{"type": "text", "text": text, "x": 0.05, "y": 0.15, "w": 0.9, "h": 0.7}]}})


def test_the_picture_is_kept_in_the_project_and_sized_in_1080_px(tmp_path, drawn):
    reply = _ask(tmp_path, {})
    assert reply["success"] and reply["path"].startswith("assets/image/overlays/banner_")
    with Image.open(tmp_path / reply["path"]) as picture:
        assert picture.size == (2 * reply["width"], 2 * reply["height"])  # drawn at twice the size, sharp at 4K
    assert "Caution: steep steps" in drawn[0][0].html


def test_other_words_are_another_file(tmp_path, drawn):
    assert _ask(tmp_path, {})["path"] != _ask(tmp_path, {}, text="Closed today")["path"]


def test_text_has_no_panel_behind_it(tmp_path, drawn):
    _ask(tmp_path, {}, kind="text")
    _ask(tmp_path, {}, kind="banner")
    text, banner = drawn[0][0].html, drawn[1][0].html
    assert "background:none" in text and "border:3px solid transparent" in text
    assert "background:none" not in banner
