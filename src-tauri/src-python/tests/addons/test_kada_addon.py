"""The Kada theme add-on (addons/kada): its theme loads and its page layout template is read without complaint."""

import json
import shutil
from pathlib import Path

from services import video_text
from services.hudtheme import cards, layout, model

KADA = Path(__file__).resolve().parents[4] / "addons" / "kada"


def test_the_kada_template_loads_cleanly(monkeypatch, tmp_path):
    shutil.copytree(KADA, tmp_path / "kada")
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path))
    warned = []
    monkeypatch.setattr(layout.logger, "warning", lambda *a: warned.append(a))
    monkeypatch.setattr(model.logger, "warning", lambda *a: warned.append(a))
    theme = model.load_theme("kada")
    assert theme["font"].endswith("NotoSansJP.ttf")
    assert theme["number_font"].endswith("BarlowCondensed-Bold.ttf")
    template = json.loads((KADA / "layout.navilayout.json").read_text(encoding="utf-8"))
    entries = layout.merge(theme["layout"], template["hud"]["layout"])
    assert warned == []
    # the built-in leg cards are off: banners carry the leg, the compass is its own element
    assert [n for n in ("next", "leg_banner", "remaining", "leg_rail", "place") if entries[n].show] == []
    assert entries["totals"].show
    assert entries["compass"].show
    sources = {i.get("source") for n in layout.custom_for(entries, "legs") for i in entries[n].items}
    assert {"route_distance_left", "route_time_left", "leg_distance", "leg_time", "mode_name", "place_name", "recent_place"} <= sources
    assert all(layout.custom_for(entries, where) for where in ("legs", "stops"))
    assert template["layout"] == {}


def test_kada_draws_its_own_cards_without_the_subtitle(monkeypatch, tmp_path):
    shutil.copytree(KADA, tmp_path / "kada")
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path))
    monkeypatch.setenv("NAVIVI_STYLES_DIR", str(tmp_path / "styles"))
    theme, labels = model.load_theme("kada"), {**video_text.labels_for("ja"), "subtitle": "副題 "}
    assert "副題" not in cards.title_card(theme, "コース", True, "駅", "駅", labels).html
    leg = cards.totals_card(theme, 7.7, 1200, labels, leg=True, mode="ferry").html
    assert "フェリー" in leg and "border-left:7px solid" in leg
    assert "0 3px 2px" in cards.compass_card(theme, 90, labels).html
    for card in (cards.mode_bar(theme, [("walking", 8.7, 60)], labels),
                 cards.totals_card(theme, 24.0, 600, labels, remaining=True), cards.totals_card(theme, 24.0, 600, labels)):
        assert "0 4px 0" in card.html  # Kada's plate, not the built-in card


def test_the_previous_stop_number_is_white_on_its_pin(monkeypatch, tmp_path):
    shutil.copytree(KADA, tmp_path / "kada")
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path))
    monkeypatch.setenv("NAVIVI_STYLES_DIR", str(tmp_path / "styles"))
    theme = model.load_theme("kada")
    bar = json.loads((KADA / "layout.navilayout.json").read_text(encoding="utf-8"))["hud"]["layout"]["custom2"]
    entry = layout.merge({"custom2": bar})["custom2"]
    assert "color:#fff" in cards.custom_card(theme, entry, {"prev_glyph": "+1", "texts": {}, "counters": {}}).html


def test_a_long_name_is_shrunk_whole_and_a_wrapped_title_hugs_its_words(monkeypatch, tmp_path):
    from playwright.sync_api import sync_playwright

    from services.hudtheme import render

    shutil.copytree(KADA, tmp_path / "kada")
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path))
    monkeypatch.setenv("NAVIVI_STYLES_DIR", str(tmp_path / "styles"))
    theme = model.load_theme("kada")
    entry = layout.merge(json.loads((KADA / "layout.navilayout.json").read_text(encoding="utf-8"))["hud"]["layout"])["custom6"]
    width = "e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect().width - e.getBoundingClientRect().width; }"
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--disable-gpu"])
        page = render._new_page(browser, 1.8, theme["font"], theme["number_font"])
        for name in ("Ajigamine Gyoja-do", "Tomogashima Small Observatory"):
            page.evaluate("h => { document.body.innerHTML = h; }", cards.custom_card(theme, entry, {"texts": {"place_name": name}}).html)
            page.evaluate(render._FIT_JS)
            assert page.locator(".fit").first.evaluate(width) <= 0  # no part of a pixel left for an ellipsis
        title = cards.title_card(theme, "Tomogashima Island and Kada Area", True, "Kada Station", "Kada Station", video_text.labels_for("en"))
        page.evaluate("h => { document.body.innerHTML = h; }", title.html)
        page.evaluate(render._FIT_JS)
        assert page.locator(".card").bounding_box()["width"] < 400  # 510 with the room the wrapped words left
        browser.close()


def test_kadas_outro_is_drawn_in_its_own_font_without_a_warning(monkeypatch, tmp_path):
    from services.hudtheme import styles
    from services.vdoprocessing import outro_themed as ot

    shutil.copytree(KADA, tmp_path / "kada")
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path))
    monkeypatch.setenv("NAVIVI_STYLES_DIR", str(tmp_path / "styles"))
    warned = []
    monkeypatch.setattr(styles.logger, "warning", lambda *a: warned.append(a))
    monkeypatch.setattr(video_text, "current_labels", lambda: video_text.labels_for("ja"))
    theme, size = model.load_theme("kada"), (640, 360)
    screens = [ot.Screen("S", "加太駅", "", None, None, None), ot.Screen("1", "<b>社</b>", "説明", None, 0.92, 19, "walking")]
    html = ot.page_html(screens, theme, {"title": "友ヶ島", "kicker": "和歌山", "subtitle": "葛城修験"}, size)
    assert warned == []  # a broken page would fall back to the built-in one
    assert "つぎの目的地" in html and "徒歩出発点" in html and "<b>社</b>" not in html

    own, plain = (list(ot.capture_frames(html, [0.0], size, font))[0] for font in (theme["font"], ""))
    assert own.shape == (360, 640, 3) and (own != plain).any()
    assert ot.capture_backdrop(html, size, theme["font"]).getpixel((320, 60)) != tuple(own[60, 320])  # the title is gone
