"""redraw_cards: the card pictures drawn again for a new text size, under the same names, without the map."""

import hashlib
import json

from PIL import Image

from services.cli import card_commands
from services.hudtheme import render
from services.vdoprocessing.pydeckrecorder.themed_leg import ThemedLegHud
from tests.test_leg_cards import BANNER, CUSTOM, WINDOWS


def _fake(monkeypatch):
    # A picture as big as the scale says, so a redraw at a new scale shows in the size.
    monkeypatch.setattr(render, "render_cards", lambda cards, scale: [Image.new("RGBA", (round(100 * scale), round(50 * scale)), (9, 9, 9, 255)) for _ in cards])


def _leg(tmp_path, hud):
    leg = ThemedLegHud(hud, "sea", "walking", (2.0, 1800), (8.0, 7200), stopby_glyphs=["+1", "+2"],
                       sidecar=tmp_path / "02_waypoint_01_banners.json", cards_file=tmp_path / "02_waypoint_01_leg.cards.json")
    places = leg.places_of(BANNER, "加太港", ("S", "2"), {"番所"})
    leg.prepare((1920, 1080), places, [(0.3, "+1"), (0.6, "+2")], [k / 20 for k in range(21)], [0.0, 90.0, 180.0], WINDOWS)
    for i in range(10):
        leg.log_frame(i / 10)
    leg.write_trace()
    return leg


def test_redraw_keeps_the_names_and_grows_the_pictures(tmp_path, monkeypatch):
    _fake(monkeypatch)
    base = {"layout": CUSTOM, "fingerprint": "abc"}
    leg = _leg(tmp_path, base)
    before = json.loads(leg.cards_path.read_text(encoding="utf-8"))
    names = {f for c in before["cards"] for f in c["states"].values()}
    size = Image.open(tmp_path / next(iter(names))).size

    assert card_commands.redraw_file(leg.cards_path, {**base, "text_scale": 1.5, "theme": "sea"})

    after = json.loads(leg.cards_path.read_text(encoding="utf-8"))
    assert {f for c in after["cards"] for f in c["states"].values()} == names
    assert Image.open(tmp_path / next(iter(names))).size[0] > size[0]
    assert all(a["width"] > b["width"] and (a["x"], a["y"], a["anim"]) == (b["x"], b["y"], b["anim"]) for a, b in zip(after["cards"], before["cards"]))
    assert after["trace"] == before["trace"] and after["draw"] == before["draw"]


def test_a_file_without_a_draw_record_is_left_alone(tmp_path):
    file = tmp_path / "old.cards.json"
    file.write_text(json.dumps({"version": 1, "cards": [], "trace": {}}), encoding="utf-8")
    assert card_commands.redraw_file(file, {}) is False


def test_a_failure_is_one_json_result(tmp_path):
    reply = card_commands.run_card_action("redraw_cards", {"job_config": str(tmp_path / "missing.json")})
    assert reply["success"] is False and reply["error"] and "Traceback" in reply["traceback"]


def test_the_text_size_in_job_config_settings_reaches_the_redraw(tmp_path, monkeypatch):
    _fake(monkeypatch)
    video = tmp_path / "assets" / "video" / "route"
    video.mkdir(parents=True)
    leg = _leg(video, {"layout": CUSTOM, "fingerprint": "abc"})
    before = json.loads(leg.cards_path.read_text(encoding="utf-8"))["cards"]
    hud = {"theme": "sea", "layout": CUSTOM, "text_scale": 1.5}
    (tmp_path / "job_config.json").write_text(json.dumps({"project_name": "p", "settings": {"hud": hud}}), encoding="utf-8")

    reply = card_commands.redraw_cards({"job_config": str(tmp_path / "job_config.json")})

    after = json.loads(leg.cards_path.read_text(encoding="utf-8"))["cards"]
    assert reply == {"success": True, "legs": 1}
    assert all(a["width"] > b["width"] and a["height"] > b["height"] for a, b in zip(after, before))


def _pictures(tmp_path, monkeypatch, cards_):
    # A picture whose color follows the card's html and look class, so a look shows in the bytes.
    def fake(cards, scale):
        return [Image.new("RGBA", (100, 50), (hashlib.sha1((c.html + c.look_class).encode()).digest()[0], 9, 9, 255)) for c in cards]
    monkeypatch.setattr(render, "render_cards", fake)
    video = tmp_path / "assets" / "video" / "route"
    video.mkdir(parents=True)
    leg = _leg(video, {"layout": CUSTOM, "fingerprint": "abc"})
    hud = {"theme": "sea", "layout": CUSTOM, **({"cards": cards_} if cards_ else {})}
    (tmp_path / "job_config.json").write_text(json.dumps({"project_name": "p", "settings": {"hud": hud}}), encoding="utf-8")
    card_commands.redraw_cards({"job_config": str(tmp_path / "job_config.json")})
    data = json.loads(leg.cards_path.read_text(encoding="utf-8"))
    return {f: (video / f).read_bytes() for c in data["cards"] for f in c["states"].values()}


def test_redraw_uses_the_look(tmp_path, monkeypatch):
    bold = _pictures(tmp_path / "a", monkeypatch, None)
    minimal = _pictures(tmp_path / "b", monkeypatch, {"look": "minimal"})
    assert bold != minimal


def test_redraw_without_card_files(tmp_path):
    (tmp_path / "job_config.json").write_text(json.dumps({"project_name": "p", "settings": {"hud": {"theme": "sea", "layout": CUSTOM}}}), encoding="utf-8")
    assert card_commands.redraw_cards({"job_config": str(tmp_path / "job_config.json")}) == {"success": True, "legs": 0}
