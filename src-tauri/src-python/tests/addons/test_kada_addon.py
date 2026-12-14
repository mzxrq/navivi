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
    assert [n for n in ("next",) if entries[n].show] == []
    assert entries["totals"].show
    assert entries["leg_banner"].show and not entries["place"].show
    assert entries["remaining"].show and entries["compass"].show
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
    for card in (cards.compass_card(theme, 90, labels), cards.mode_bar(theme, [("walking", 8.7, 60)], labels),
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
