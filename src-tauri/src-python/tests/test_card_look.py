import json
import re
from pathlib import Path

from services import video_text
from services.hudtheme import cards, clip_card, layout, model, render
from services.hudtheme.look import LOOK_CSS, Look, page_class, read_look, themed

JA = video_text.labels_for("ja")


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


def test_the_place_card_cache_key_follows_the_corners(tmp_path):
    paths = []
    for corners in ("rounded", "pill"):
        project = tmp_path / corners
        project.mkdir()
        (project / layout.FILE_NAME).write_text(json.dumps({"theme": "light", "cards": {"look": "solid", "corners": corners}}), encoding="utf-8")
        paths.append(clip_card.place_picture(project, "神社", "1", (1920, 1080))["path"])
    assert paths[0] != paths[1]


class _Page:
    def route(self, *args):
        pass


class _Browser:
    def new_page(self, **kwargs):
        page = _Page()
        page.set_content = lambda html: setattr(page, "html", html)
        return page


def test_the_page_has_the_look_css_only_for_a_look_class():
    assert LOOK_CSS in render._new_page(_Browser(), 1.0, look=True).html
    assert LOOK_CSS not in render._new_page(_Browser(), 1.0).html


def test_layout_read_keeps_the_look_and_the_leg_fingerprint_ignores_it(tmp_path):
    def fp(cards_):
        (tmp_path / "job_config.json").write_text(json.dumps({"settings": {"hud": {"theme": "light", **({"cards": cards_} if cards_ else {})}}}), encoding="utf-8")
        return layout.read(tmp_path).get("cards"), layout.fingerprint(tmp_path, legs=True)
    (look, plain), (kept, with_look) = fp(None), fp({"look": "glass"})
    assert look is None and kept == {"look": "glass"} and plain == with_look


def test_leg_fingerprint_ignores_the_look(tmp_path):
    def both(cards_):
        (tmp_path / "job_config.json").write_text(json.dumps({"settings": {"hud": {"theme": "light", "cards": cards_}}}), encoding="utf-8")
        return layout.fingerprint(tmp_path, legs=True), layout.fingerprint(tmp_path)
    (leg_a, full_a), (leg_b, full_b) = both({"look": "glass"}), both({"look": "solid"})
    assert leg_a == leg_b and full_a != full_b


def test_project_hud_gives_legs_their_own_fingerprint(tmp_path):
    (tmp_path / "job_config.json").write_text(json.dumps({"settings": {"hud": {"theme": "light", "cards": {"look": "glass"}}}}), encoding="utf-8")
    hud = layout.project_hud(tmp_path, {}, "T")
    assert hud["leg_fingerprint"] == layout.fingerprint(tmp_path, legs=True) != hud["fingerprint"]


def test_place_card_cache_follows_the_look(tmp_path):  # guard: the key already holds the card's html and look class
    paths = []
    for look in ("bold", "glass"):
        project = tmp_path / look
        project.mkdir()
        (project / layout.FILE_NAME).write_text(json.dumps({"theme": "light", "cards": {"look": look}}), encoding="utf-8")
        paths.append(clip_card.place_picture(project, "神社", "1", (1920, 1080))["path"])
    assert paths[0] != paths[1]
