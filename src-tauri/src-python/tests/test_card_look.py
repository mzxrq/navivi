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
    on = _next({"look": "solid"}).html
    off = _next({"look": "solid", "next": {"heading": False, "number": False, "previous": False}}).html
    assert "つぎは" in on and "border-radius:50%" in on and "前の地点" in on
    assert "つぎは" not in off and "border-radius:50%" not in off and "前の地点" not in off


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
