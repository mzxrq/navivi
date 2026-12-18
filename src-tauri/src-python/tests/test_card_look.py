from services.hudtheme.look import Look, page_class, read_look, themed


def test_missing_or_broken_is_bold():
    assert read_look(None) == Look()
    assert read_look({"look": "neon", "card": "red", "corners": 3, "next": "yes"}) == Look()


def test_fields_fall_back_one_by_one():
    got = read_look({"look": "glass", "card": "red", "text": "#112233", "corners": "pill", "next": {"previous": False}})
    assert got == Look(name="glass", text="#112233", corners="pill", previous=False)


def test_solid_colors():
    theme = {"panel": "#111111", "text": "#FFFFFF", "ink": "#FFFFFF", "gold": "#E6E6E6"}
    out = themed(theme, Look(name="solid"))
    assert (out["panel"], out["text"], out["gold"]) == ("#FFFFFF", "#1A1A1A", "#5F6368")
    assert themed(theme, Look(name="solid", card="#203040"))["text"] == "#FFFFFF"
    assert themed(theme, Look(name="solid", card="#203040"))["gold"] == "#D4D8E0"


def test_bold_untouched_and_classes():
    theme = {"panel": "#FFFFFF", "text": "#1A1A1A", "ink": "#1A1A1A", "gold": "#1A1A1A"}
    assert themed(theme, Look()) is theme
    assert page_class(Look()) == ""
    assert page_class(Look(name="minimal", corners="square")) == "look-minimal corners-square"


import re
from pathlib import Path

from services import video_text
from services.hudtheme import cards, model
from services.hudtheme.look import LOOK_CSS

JA = video_text.labels_for("ja")


def _next(look=None):
    return cards.next_card(model.load_theme("light", look=look), "2", "番所", "1", "加太港", JA)


def test_no_look_draws_todays_html():
    bold = _next({"look": "bold"})
    assert _next().html == _next(None).html == bold.html and bold.look_class == ""


def test_solid_next_card():
    card = _next({"look": "solid"})
    assert card.look_class == "look-solid corners-rounded" and "background:#FFFFFF" in card.html


def test_glass_panel_is_92_percent():
    assert "background:#2A2E37EB" in _next({"look": "glass"}).html


def test_next_lines_off():
    on = _next({"look": "solid"})
    off = _next({"look": "solid", "next": {"heading": False, "number": False, "previous": False}})
    assert on.look_class == "look-solid corners-rounded"
    assert off.look_class == "look-solid corners-rounded next-no-heading next-no-previous next-no-number"
    assert off.html == on.html  # the template is untouched; the page's CSS hides the lines
    for rule in ("next-no-heading", "next-no-previous", "next-no-number"):
        assert f"body.{rule} " in LOOK_CSS


def test_bold_page_has_no_look_css_and_templates_unchanged():
    assert _next().look_class == "" and _next({"look": "bold", "next": {"heading": False}}).look_class == "next-no-heading"


def test_design_files_unchanged_fingerprint(tmp_path, monkeypatch):
    from services import addons
    from services.hudtheme import layout
    monkeypatch.setenv("NAVIVI_STYLES_DIR", str(tmp_path / "no-styles"))
    monkeypatch.setattr(addons, "BUILTIN_DIR", Path(addons.__file__).parent / "builtin")
    (tmp_path / "hud.json").write_text('{"theme": "light"}', encoding="utf-8")
    assert layout.fingerprint(tmp_path) == "2dc68adfbe2818ce"  # RECORDED["light"] in test_hud_fingerprint.py


def test_strip_and_compass_ignore_the_look():
    theme = model.load_theme("light", look={"look": "solid"})
    assert cards.compass_card(theme, 10, JA).look_class == ""
    assert cards.strip_card(theme, [], "a", "b").look_class == ""


def test_every_palette_caller_passes_the_look():
    root = Path(cards.__file__).parents[1]
    for name in ("hudtheme/clip_card.py", "layout_preview.py", "vdoprocessing/outro_themed.py",
                 "vdoprocessing/pydeckrecorder/themed_leg.py", "vdoprocessing/spatial_renderer/course_themed.py"):
        for call in re.findall(r"load_theme\([^\n]*", (root / name).read_text(encoding="utf-8")):
            assert "look=" in call, (name, call)
