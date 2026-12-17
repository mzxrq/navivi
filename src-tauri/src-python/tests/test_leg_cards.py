"""The leg card file: every shown card with its states, and a trace of every frame the leg writes."""

import asyncio
import json

from PIL import Image

from services.hudtheme import render
from services.vdoprocessing.pydeckrecorder.frame_sink import FrameSink
from services.vdoprocessing.pydeckrecorder.themed_leg import CARDS, ThemedLegHud

BANNER = [("加太駅", "S", False), ("番所", None, True), ("岬", None, True), ("加太港", "2", False)]
WINDOWS = [(0, 1), (1, 2), (2, 3)]  # two stop-bys: the next stop changes twice
CUSTOM = {"leg_rail": {"show": True}, "custom1": {"anchor": "top-left", "w": 300, "h": 60, "anim": "slide", "items": [
    {"type": "text", "text": "Kada", "x": 0, "y": 0, "w": 0.5, "h": 1},
    {"type": "counter", "source": "distance_left", "x": 0.5, "y": 0, "w": 0.5, "h": 1}]}}


class _Page:
    async def evaluate(self, *args):
        pass


def _leg(tmp_path, monkeypatch):
    monkeypatch.setattr(render, "render_cards", lambda cards, scale: [Image.new("RGBA", (120, 80)) for _ in cards])
    hud = ThemedLegHud({"layout": CUSTOM, "fingerprint": "abc"}, "sea", "walking", (2.0, 1800), (8.0, 7200),
                       stopby_glyphs=["+1", "+2"], sidecar=tmp_path / "02_waypoint_01_banners.json",
                       cards_file=tmp_path / "02_waypoint_01_leg.cards.json")
    places = hud.places_of(BANNER, "加太港", ("S", "2"), {"番所"})
    shares = [k / 20 for k in range(21)]
    hud.prepare((1920, 1080), places, [(0.3, "+1"), (0.6, "+2")], shares, [0.0, 90.0, 180.0], WINDOWS)
    return hud


def test_the_card_file_lists_every_shown_card_with_its_states(tmp_path, monkeypatch):
    hud = _leg(tmp_path, monkeypatch)

    data = json.loads(hud.cards_path.read_text(encoding="utf-8"))
    by_name = {c["name"]: c for c in data["cards"]}

    assert (data["version"], data["frame"]) == (1, [1920, 1080])
    shown = {n for n in (*CARDS, *hud.custom) if hud._layer_entries[n].show}
    assert set(by_name) == shown
    assert by_name["next"]["by"] == "window" and set(by_name["next"]["states"]) == {"0-1", "1-2", "2-3"}
    assert by_name["remaining"]["by"] == by_name["leg_rail"]["by"] == "share"
    assert by_name["compass"]["by"] == "heading" and set(by_name["compass"]["states"]) == {"0", "90", "180"}
    assert by_name["leg_banner"]["by"] == "none" and by_name["custom1"]["by"] == "share"
    assert all(c["anim"] == "none" for c in data["cards"] if c["name"] != "custom1")
    assert by_name["custom1"]["anim"] == "slide"
    assert all((tmp_path / f).is_file() for c in data["cards"] for f in c["states"].values())


def test_the_old_banner_file_keeps_only_the_custom_banners_and_the_compass(tmp_path, monkeypatch):
    hud = _leg(tmp_path, monkeypatch)

    old = json.loads(hud.sidecar.read_text(encoding="utf-8"))

    assert [b["name"] for b in old["banners"]] == ["custom1", "compass"]


def test_the_trace_covers_every_frame_and_logs_the_window(tmp_path, monkeypatch):
    hud = _leg(tmp_path, monkeypatch)
    fps, frames = 10, 30

    for i in range(frames):  # frames 0-2 (opening) and 27-29 (arrival hold) are written without a show
        if 3 <= i < 27:
            window = WINDOWS[min(2, (i - 3) // 8)]
            asyncio.run(hud.show(_Page(), (i - 3) / 23, 90.0, window, i / fps))
        hud.log_frame(i / fps)
    hud.write_trace()

    trace = json.loads(hud.cards_path.read_text(encoding="utf-8"))["trace"]

    assert trace["seconds"][0] == 0 and trace["seconds"][-1] == (frames - 1) / fps
    assert len(trace["seconds"]) == len(trace["share"]) == len(trace["heading"]) == len(trace["window"]) == frames
    assert trace["window"][0] == [0, 1] and trace["window"][3] == [0, 1]  # the opening shows the first window
    assert trace["window"][11] == [1, 2] and trace["window"][-1] == [2, 3]  # changes at each stop-by passed
    assert trace["share"][-1] == trace["share"][-2]  # a hold frame repeats the last state


def test_the_sink_reports_every_frame_it_writes():
    class _Proc:
        class stdin:
            write = staticmethod(lambda data: None)

            @staticmethod
            async def drain():
                pass

    sink = FrameSink.__new__(FrameSink)
    sink.proc_ref, sink.frame_state, seen = {"proc": _Proc}, {"count": 0, "last": None}, []
    sink.on_write = seen.append

    for _ in range(3):
        asyncio.run(sink.write(b"x"))

    assert seen == [0, 1, 2]
