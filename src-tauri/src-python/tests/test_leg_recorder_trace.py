"""The 3D leg recorder tells the page and the clip exactly what it did before (tests/leg_trace.py).

A change here is a change to the videos. Rewrite the golden file only on purpose: NAVIVI_UPDATE_GOLDENS=1.
"""

import itertools
import json
import os
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from services.vdoprocessing.pydeckrecorder.pedestrian import render_residential_leg_pydeck
from services.vdoprocessing.pydeckrecorder import stopby_pause
from tests import leg_trace

GOLDEN = Path(__file__).parent / "golden" / "leg_recorder_trace.json"
LEG = [(34.4400 + i * 0.0002, 135.7300 + (i % 7) * 0.0001) for i in range(40)]  # about 900 m, with turns


def _photo(tmp_path, name, shade):
    path = tmp_path / f"{name}.jpg"
    cv2.imwrite(str(path), np.full((90, 160, 3), shade, np.uint8))
    return str(path)


class _ThemedHud:
    """A project's themed cards, standing in: what the recorder asks of them is kept in `log`."""

    unit = 1.0

    def __init__(self):
        self.log = []

    def margins(self, output_size, top, bottom):
        return top + 10, bottom + 10

    def room(self, frame):
        return [(0.0, 0.0, 200.0, 80.0)]

    def cards_room(self, frame):
        return self.room(frame)

    def places_of(self, items, dest, badges, passed):
        self.log.append(["places", [i[0] for i in items], dest, list(badges), sorted(passed)])
        return [SimpleNamespace(glyph=str(k)) for k in range(len(items))]

    def prepare(self, output_size, places, passed, shares, headings, windows, compass, heights=None):
        self.log.append(["prepare", list(output_size), passed, len(shares), len(headings), [list(w) for w in windows], compass])

    async def start(self, page):
        await page.evaluate("themed-start")

    async def show(self, page, share, heading, window, seconds=1e9):
        await page.evaluate("themed-show", [share, heading, list(window)])

    def rail_top(self):
        return 300


def _scenarios(tmp_path):
    start, dest, spot = (_photo(tmp_path, n, s) for n, s in (("start", 60), ("dest", 120), ("spot", 180)))
    return {
        "plain": {},
        "first_leg_with_photos": dict(
            start_popup_image=start, dest_popup_image=dest, dest_image_display="cover", route_chain=["Start", "Shrine"],
            hud_card_png=lambda *a: b"card", start_cue_seconds=3.0),
        "pip_stopby_and_cues": dict(
            dest_popup_image=dest, dest_image_display="pip", hold_end_card=True, arrival_wait_seconds=2.0,
            route_chain=["Temple", "Shrine"], stopby_chain=[["Tea house", 1, 34.4440, 135.7303]],
            landmarks=[
                {"lat": 34.4440, "lon": 135.7303, "label": "Tea house", "popup_image": spot, "connect_to_route": True},
                {"lat": 34.4420, "lon": 135.7302, "label": "Old gate", "popup_image": spot},  # passed: a pip card
                {"lat": 34.4460, "lon": 135.7304, "label": "View", "popup_image": spot, "walk_seconds": 4.0,
                 "show_seconds": 2.0, "hide_seconds": 4.0, "piece": 0},  # a {view wait} street view
            ],
            pace_cues={}, leg_elevations=[100.0 + i * 3 for i in range(40)]),
        "handoff_to_next_leg": dict(dest_popup_image=dest, dest_image_display="pip", hold_end_card=True,
                                    end_view_path=str(tmp_path / "end_view.json")),
        # out of a return stop: carries the previous leg's card and line on, shows a stop-by at the departure
        "after_a_return_stop": dict(
            opening_photo=False, dest_pin=False, total_stops=3, stop_number=2, prior_label="Before",
            prior_trail=[[135.7295, 34.4390], [135.7300, 34.4400]], prior_pin={"glyph": "1", "color": [1, 2, 3]},
            opening_view={"lon": 135.7300, "lat": 34.4400, "zoom": 16.0, "pitch": 0.0,
                          "card": {"image": start, "box": [10, 10, 100, 60], "anchor": [60, 70], "marker": [60, 100],
                                   "lonlat": [135.7300, 34.4400]}},
            landmarks=[{"lat": 34.4600, "lon": 135.7600, "label": "Far spring", "popup_image": spot,
                        "connect_to_route": True, "pops_after": "", "wait_seconds": 2.0, "waypoint_id": "far"}]),
        "themed_cards": dict(
            themed=_ThemedHud(), dest_popup_image=dest, route_chain=["Temple", "Shrine"],
            stopby_chain=[["Tea house", 1, 34.4440, 135.7303]], leg_elevations=[100.0 + i * 3 for i in range(40)],
            landmarks=[{"lat": 34.4440, "lon": 135.7303, "label": "Tea house", "popup_image": spot, "connect_to_route": True}]),
        # cards that pop up after a stop-by without a walk: one off the frame, one quiet and closed
        "cards_after_a_stopby": dict(
            themed=_ThemedHud(), dest_popup_image=dest, route_chain=["Temple", "Shrine"],
            stopby_chain=[["Tea house", 1, 34.4440, 135.7303], ["Far spring", 2, 34.4600, 135.7600]],
            landmarks=[
                {"lat": 34.4440, "lon": 135.7303, "label": "Tea house", "popup_image": spot, "connect_to_route": True,
                 "waypoint_id": "tea"},
                {"lat": 34.4600, "lon": 135.7600, "label": "Far spring", "popup_image": spot, "connect_to_route": True,
                 "pops_after": "tea", "wait_seconds": 2.0, "waypoint_id": "far"},
                {"lat": 34.4445, "lon": 135.7305, "label": "Shut gate", "popup_image": spot, "connect_to_route": True,
                 "pops_after": "tea", "quiet": True, "inaccessible": True, "waypoint_id": "gate"},
            ]),
        "short_and_slow_arrival": dict(target_duration_seconds=6.0, arrival_slow_seconds=1.5, arrival_hold_seconds=1.0,
                                       progress=None),
    }


def _record(tmp_path, monkeypatch, name, extra):
    trace = leg_trace.Trace()
    leg_trace.install(monkeypatch, trace)
    monkeypatch.setattr(stopby_pause, "_card_numbers", itertools.count())  # card file names count up across the process: keep every trace order-free
    out = tmp_path / name / "02_waypoint_01_Shrine.mp4"
    out.parent.mkdir()
    extra.pop("progress", None)
    themed = extra.get("themed")
    produced = render_residential_leg_pydeck(
        list(LEG), "Shrine", str(out), fps=6, output_size=(640, 360), mapbox_key="pk.test", **extra)
    if themed:
        trace.add("themed", themed.log)
    trace.add("produced", [Path(p).name for p in produced])
    return trace


@pytest.mark.parametrize("name", ["plain", "first_leg_with_photos", "pip_stopby_and_cues", "handoff_to_next_leg", "after_a_return_stop", "themed_cards", "cards_after_a_stopby", "short_and_slow_arrival"])
def test_the_recorder_does_what_it_did(tmp_path, monkeypatch, name):
    trace = _record(tmp_path, monkeypatch, name, _scenarios(tmp_path)[name])
    got = trace.summary()
    assert got["frames"] > 10
    golden = json.loads(GOLDEN.read_text(encoding="utf-8")) if GOLDEN.exists() else {}
    if os.environ.get("NAVIVI_UPDATE_GOLDENS") == "1":
        golden[name] = got
        GOLDEN.write_text(json.dumps(golden, indent=2, sort_keys=True), encoding="utf-8")
    full = tmp_path / f"{name}.trace.txt"
    full.write_text("\n".join(trace.events), encoding="utf-8")
    assert golden.get(name) == got, f"the recorder's behavior changed; full trace: {full}"
