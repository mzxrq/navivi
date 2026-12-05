"""The course overview keeps moving to its end (goal hold, quiet rings, permit warning), and a walking leg rings
the places that have nothing to tell. CPU only."""
import cv2
import numpy as np
import pytest

from services import tuning
from services.localization.cues import strip_cues
from services.mapfetcher.graphicengine import GraphicsEngine
from services.vdoprocessing.pydeckrecorder.ripple import ring_seconds, ripple_frame
from services.vdoprocessing.spatial_renderer.course_timing import (_Scene, _course_timing, distance_at)
from services.vdoprocessing.spatial_renderer.permit import PermitCallout
from services.vdoprocessing.spatial_renderer import SpatialRenderer
from services.vdoprocessing.spatial_renderer.pins import PinPainter

W, H = 1280, 720


def _stop(index, dist, **data):
    return {"index": index, "cue_key": str(index), "course_dist": dist, "x": 100 * index, "y": 300, "data": data}


def _timing(cues, extras=()):
    numbered = [_stop(1, 300.0), _stop(2, 600.0), _stop(3, 900.0)]
    return _course_timing(cues, 60.0, numbered, list(extras), 1000.0)


def test_the_trace_waits_at_the_last_stop_while_the_totals_are_said_and_ends_at_the_goal():
    t = _timing({"start": 2.0, "1": 6.0, "2": 12.0, "3": 18.0, "distance": 30.0, "end": 36.0})
    assert distance_at(t.anchors, 29.5) == pytest.approx(900.0)
    assert distance_at(t.anchors, 36.0) == pytest.approx(900.0)
    assert 900.0 < distance_at(t.anchors, 37.0) < 1000.0
    assert t.trace_end == pytest.approx(36.0 + tuning.COURSE_GOAL_LEG_SECONDS)


def test_a_last_stop_not_yet_reached_is_reached_just_before_the_totals():
    t = _timing({"start": 2.0, "1": 6.0, "2": 12.0, "distance": 30.0, "end": 36.0})
    assert distance_at(t.anchors, 29.5) == pytest.approx(900.0) and distance_at(t.anchors, 33.0) == pytest.approx(900.0)


def test_totals_said_after_the_goal_keep_the_old_pace():
    t = _timing({"start": 2.0, "1": 6.0, "2": 12.0, "3": 18.0, "end": 24.0, "distance": 30.0})
    assert t.trace_end <= 24.0 + 1e-6


@pytest.mark.parametrize("cues, at", [
    ({"extras": 40.0, "permit": 50.0}, 50.0), ({"extras": 40.0}, 42.0), ({}, None),
])
def test_the_permit_warning_comes_at_its_cue_else_just_after_the_stopbys(cues, at):
    extras = [_stop(4, 0.0, is_stopby=True, permit_note="Get a permit")]
    assert _timing(cues, extras).permit_at == at


def test_the_permit_cue_is_never_spoken():
    clean, cues = strip_cues("ただし、{permit}同意書が必要です。")
    assert clean == "ただし、同意書が必要です。" and [c.tag for c in cues] == ["permit"]


def _renderer():
    renderer = SpatialRenderer.__new__(SpatialRenderer)
    renderer.config = {"overview_style": "course"}
    renderer.graphics = GraphicsEngine()
    renderer.pins = PinPainter(renderer.graphics)
    return renderer


def test_only_the_permit_place_keeps_ringing_from_its_warning_on():
    start = _stop(0, 0.0)
    spot = dict(_stop(4, 0.0, is_stopby=True), course_at=40.0)
    permit = dict(_stop(5, 0.0, is_stopby=True, permit_note="Get a permit"), course_at=41.0)
    scene = _Scene([start, _stop(1, 300.0)], [spot, permit], [], {}, set(), {}, {}, 6, 30, None)
    timing = _timing({"extras": 40.0, "permit": 50.0}, [spot, permit])
    rings = _renderer().course.marks._course_ripples(scene, timing)
    later = [(at, x) for at, x, _y, _c in rings if at > 42.0]
    assert {x for _at, x in later} == {500} and later[0][0] == 50.0
    assert later[-1][0] > timing.end_at - 3.0
    assert all(b[0] - a[0] == pytest.approx(tuning.COURSE_PERMIT_RIPPLE_STEP_SECONDS) for a, b in zip(later, later[1:]))


def test_the_permit_warning_dims_all_but_its_place_and_draws_the_badge():
    frame = np.full((H, W, 3), 200, np.uint8)
    pin = (900.0, 200.0)
    callout = PermitCallout(GraphicsEngine(), [(pin, "管理事務所で同意書が必要", None)], [], W, H, 10.0)
    assert np.array_equal(callout.draw(frame.copy(), 9.0), frame)
    out = callout.draw(frame.copy(), 15.7)  # the pulsing ring is wide then, clear of the pin's own point
    assert out[700, 60, 0] < 140 and out[int(pin[1]), int(pin[0]), 0] > 185
    sprite, x, y = callout.banners[0]
    sh, sw = sprite.shape[:2]
    assert 0 <= x <= W - sw and 0 <= y <= H - sh
    assert np.abs(out[y:y + sh, x:x + sw].astype(int) - 200).max() > 100


def test_the_banner_keeps_its_distance_from_a_card_even_where_the_route_is_in_the_way():
    pin, card = (400.0, 300.0), (420, 180, 520, 300)
    route = [(x - 6, y - 6, x + 6, y + 6) for x in range(0, W, 12) for y in (380, 440, 120)]
    callout = PermitCallout(GraphicsEngine(), [(pin, "同意書が必要", card)], [card], W, H, 10.0, route)
    sprite, x, y = callout.banners[0]
    edge, clear = int(24 * H / 1080), tuning.PERMIT_CLEARANCE_PX * H / 1080
    x0, y0, x1, y1 = x + edge, y + edge, x + sprite.shape[1] - edge, y + sprite.shape[0] - edge
    assert x0 >= card[2] + clear - 1 or x1 <= card[0] - clear + 1 or y0 >= card[3] + clear - 1 or y1 <= card[1] - clear + 1


def test_a_legs_rings_show_on_their_frames_only():
    jpeg = cv2.imencode(".jpg", np.full((H, W, 3), 120, np.uint8))[1].tobytes()
    rings, fps = [(100, 640.0, 360.0, (51, 51, 51))], 30
    assert ripple_frame(jpeg, rings, 99, fps) is jpeg
    assert ripple_frame(jpeg, rings, 100 + int(ring_seconds() * fps) + 1, fps) is jpeg
    shown = cv2.imdecode(np.frombuffer(ripple_frame(jpeg, rings, 108, fps), np.uint8), cv2.IMREAD_COLOR)
    assert np.abs(shown.astype(int) - 120).max() > 60
