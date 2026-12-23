"""The leg card file: every shown card with its states, and a trace of every frame the leg writes."""

import asyncio
import json
from pathlib import Path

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


def test_the_rail_picture_is_the_whole_rail_at_each_step(tmp_path, monkeypatch):
    colors = {"bar": (200, 0, 0, 255), "walked": (0, 200, 0, 255), "walker": (0, 0, 200, 255)}

    def fake(cards, scale):  # the bar, its walked line and the traveller as flat colors
        pad = 2 * round(render.PAD * scale)
        return [Image.new("RGBA", tuple(round(v * scale) + pad for v in ((668, 64) if "width:44px" not in c.html else (44, 44))),
                          colors["walker" if "width:44px" in c.html else "walked" if "stroke-width=\"7\"" in c.html else "bar"])
                for c in cards]

    monkeypatch.setattr(render, "render_cards", fake)
    hud = _leg(tmp_path, monkeypatch)
    monkeypatch.setattr(render, "render_cards", fake)

    hud.write_banners([0.0, 0.5, 1.0])

    assert hud._rail is None  # nothing of the rail is left to the video
    states = {c["name"]: c["states"] for c in json.loads(hud.cards_path.read_text(encoding="utf-8"))["cards"]}["leg_rail"]
    pictures = {k: Image.open(tmp_path / f).convert("RGBA") for k, f in states.items()}
    walked = lambda image: sum(1 for p in image.getdata() if p == colors["walked"])
    assert walked(pictures["0"]) < walked(pictures["50"]) < walked(pictures["100"])  # the line grows with the walk
    assert any(p == colors["walker"] for p in pictures["50"].getdata())  # the traveller is in the picture


def test_the_sink_feeds_the_trace_through_a_cut(tmp_path, monkeypatch):
    class _Proc:
        class stdin:
            write = staticmethod(lambda data: None)

            @staticmethod
            async def drain():
                pass

    async def _nothing():
        pass

    async def _spawn(path):
        return _Proc, "tmp"

    hud, fps = _leg(tmp_path, monkeypatch), 10
    sink = FrameSink.__new__(FrameSink)
    sink.clip_starts = [0]
    sink.output_path, sink.fps, sink.produced_paths = str(tmp_path / "leg.mp4"), fps, [str(tmp_path / "leg.mp4")]
    sink.proc_ref, sink.frame_state = {"proc": _Proc}, {"count": 0, "last": None, "cuts": 0, "clip_start": 0}
    sink.finalize, sink._spawn_ffmpeg = _nothing, _spawn
    hud.watch(sink, fps)

    async def run():
        for _ in range(3):
            await sink.write(b"x")
        await sink.cut()
        for _ in range(2):
            await sink.write(b"x")

    asyncio.run(run())
    hud.write_trace()
    trace = json.loads(hud.cards_path.read_text(encoding="utf-8"))["trace"]

    assert trace["seconds"] == [0.0, 0.1, 0.2, 0.3, 0.4]  # from the leg's first frame, across the cut
    assert trace["clip_starts"] == [0.0, 0.3]  # where each clip begins, so a clip's own time is seconds - its start


def _reuse(tmp_path, monkeypatch, *, cards, force=False):
    """_reusable_leg_files for a themed leg rendered before cards were files (its stored hud part is the old one)."""
    from types import SimpleNamespace

    from services.vdoprocessing import route2vdo
    from services.vdoprocessing.route2vdo import RouteAnimator, _LegPlan

    clip = tmp_path / "02_waypoint_01_a.mp4"
    clip.write_bytes(b"x")
    (tmp_path / "02_waypoint_01_inputs.json").write_text(
        json.dumps({"fingerprint": "fp", "parts": {"route_inputs": "r", "hud": "old"}}), encoding="utf-8")
    if cards:
        (tmp_path / "02_waypoint_01_a.cards.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(route2vdo, "_output_is_valid", lambda p: True)
    monkeypatch.setattr(route2vdo, "_leg_fingerprint_parts", lambda *a, **k: {"route_inputs": "r"})
    monkeypatch.setattr(route2vdo, "stash_leg", lambda *a: None)
    monkeypatch.setattr(route2vdo, "restore_leg", lambda *a: [])
    themed = SimpleNamespace(sidecar=tmp_path / "02_waypoint_01_banners.json", fingerprint="new",
                             cards_path=tmp_path / "02_waypoint_01_a.cards.json")
    plan = _LegPlan(kwargs={}, num=1, prefix="02_waypoint_01_", output_path=str(clip), connected_ids=[], dest_id=None,
                    themed=themed, legacy_hud="old")
    animator = SimpleNamespace(out_dir=tmp_path, config={"checkpoint_enabled": True, "force_clean_legs": force})
    return RouteAnimator._reusable_leg_files(animator, plan, [], "a", {}, "fp")


def test_a_finished_leg_with_baked_cards_is_kept(tmp_path, monkeypatch):
    assert _reuse(tmp_path, monkeypatch, cards=False).files


def test_make_cards_editable_renders_a_baked_leg_again(tmp_path, monkeypatch):
    reuse = _reuse(tmp_path, monkeypatch, cards=False, force=True)

    assert reuse.files == [] and reuse.parts["hud"] == "new"


def test_a_leg_with_a_card_file_follows_its_hud_fingerprint(tmp_path, monkeypatch):
    assert _reuse(tmp_path, monkeypatch, cards=True).files == []  # clean legs compare the clean hud: the stored one is stale


def test_a_new_themed_leg_renders_clean_without_page_sections():
    from types import SimpleNamespace

    from services.vdoprocessing.route2vdo import RouteAnimator

    animator = SimpleNamespace(config={"hud": {"theme": "sea", "layout": {}}})
    ctx = SimpleNamespace(leg_totals=[(1.0, 60)], wp_by_id={})
    banners = Path("banners.json")

    clean = RouteAnimator._themed_leg_hud(animator, ctx, 0, "walking", [{"mode": "walking"}], None, banners)
    old = RouteAnimator._themed_leg_hud(animator, ctx, 0, "walking", [{"mode": "walking"}], None, banners, clean=False)

    assert clean.sidecar == banners and old.sidecar is None
