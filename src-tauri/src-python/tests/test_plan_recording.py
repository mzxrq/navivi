"""A walk is filmed from its live plan. When that fails the old recorder takes over, so only a test notices that the quick way is gone."""

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from types import SimpleNamespace

import cv2
import pytest

from services.vdoprocessing import route2vdo
from services.vdoprocessing.pydeckrecorder import browser, live_plan, pedestrian, plan_recording
from services.vdoprocessing.route2vdo import _LegReuse

COLORS = [(220, 30, 30), (30, 200, 30), (30, 30, 220), (220, 200, 30)]  # red, green, blue, yellow
PAGE = """<!doctype html><html><body style="margin:0;height:100vh"><script>
window.deckgl = {views: [], setProps(p) { this.views.push(p.viewState); },
                 getMapboxMap: () => ({loaded: () => true, _placementDirty: false})};
</script></body></html>"""


def _plan(folder, frames, clips=((0, "a.mp4"),)):
    """A plan whose page gets the next color with every instruction."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "leg.html").write_text(PAGE, encoding="utf-8")
    calls = [{"js": "(c) => { document.body.style.background = c; }", "arg": "rgb(%d, %d, %d)" % COLORS[i % 4]}
             for i in range(max(frames))]
    (folder / "plan.json").write_text(json.dumps({
        "fps": 10, "size": [320, 180], "calls": calls, "frames": frames, "rings": [],
        "clips": [{"start": start, "file": name} for start, name in clips],
    }), encoding="utf-8")
    return folder


def _colors(path):
    """Which of COLORS each frame of the video shows."""
    cap, seen = cv2.VideoCapture(str(path)), []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        b, g, r = (int(v) for v in frame[90, 160])
        seen.append(min(range(4), key=lambda i: sum(abs(x - y) for x, y in zip(COLORS[i], (r, g, b)))))
    cap.release()
    return seen


def test_the_real_browsers_film_every_picture_in_order(tmp_path, monkeypatch):
    monkeypatch.setattr(plan_recording.tuning, "WALK_PAGES_AT_ONCE", 2)
    shares = []
    film = plan_recording._film
    monkeypatch.setattr(plan_recording, "_film", lambda *a: shares.append(a[4]) or film(*a))
    frames = sorted([*range(1, 85), 7, 7, 40])  # 84 pictures, some of them held
    made = plan_recording.record_plan(_plan(tmp_path / "live", frames), str(tmp_path / "out.mp4"), "")
    assert made == [str(tmp_path / "out.mp4")]
    assert _colors(made[0]) == [(count - 1) % 4 for count in frames]
    assert len(shares) == 2 and [*shares[0], *shares[1]] == list(range(1, 85))


def test_a_stop_by_starts_a_new_clip(tmp_path):
    frames = [1, 1, 2, 3, 4, 4]
    made = plan_recording.record_plan(
        _plan(tmp_path / "live", frames, ((0, "a.mp4"), (3, "a_cont2.mp4"))), str(tmp_path / "a.mp4"), "")
    assert [_colors(path) for path in made] == [[0, 0, 1], [2, 3, 3]]


def test_a_broken_page_ends_the_filming(tmp_path):
    folder = _plan(tmp_path / "live", [1, 2])
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    plan["calls"][1]["js"] = "() => { throw new Error('no such layer'); }"
    (folder / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    with pytest.raises(ExceptionGroup):
        plan_recording.record_plan(folder, str(tmp_path / "out.mp4"), "")
    assert not list(tmp_path.glob("*.mp4"))


def test_the_map_is_waited_for_only_where_the_camera_moved():
    view = "deckgl.setProps({viewState: {longitude: v[0]}})"
    calls = [{"js": view, "arg": 1}, {"js": "x"}, {"js": view, "arg": 1}, {"js": view, "arg": 2}, {"css": "p {}"}]
    assert plan_recording._camera_moves(calls, [1, 2, 3, 4, 5]) == [True, False, False, True, False]


@pytest.mark.parametrize("moves, pages", [([True] * 10 + [False] * 30, 2), ([False] * 7, 3), ([True], 1)])
def test_the_shares_cover_every_picture_once_and_weigh_the_same(moves, pages):
    shares = plan_recording._shares(moves, pages)
    assert [i for s in shares for i in range(len(moves))[s]] == list(range(len(moves)))
    cost = [sum(3 if m else 1 for m in moves[s]) for s in shares]
    assert max(cost) - min(cost) <= 3


# Which way a walk goes


@pytest.fixture
def walk(tmp_path, monkeypatch):
    """`_run_leg` with the real plan notes; making a plan, filming it and the old recorder are only noted in `did`."""
    monkeypatch.setenv("NAVIVI_CACHE_DIR", str(tmp_path / "cache"))
    did = []
    animator = object.__new__(route2vdo.RouteAnimator)
    animator.config = {"res_route_path": str(tmp_path / "trip" / "job_config.json")}
    animator.out_dir = tmp_path / "trip" / "route"
    animator.out_dir.mkdir(parents=True)
    animator._mapbox_token = lambda: "pk.secret"
    animator._leg_hud_card_png = lambda *a, **k: None
    animator._write_piece_plan = lambda *a: None
    parts = {"route_inputs": "a", live_plan.COLOR_PART: "red"}
    animator._reusable_leg_files = lambda *a: _LegReuse([], [], [], parts)
    plan = SimpleNamespace(kwargs={"mode": "walking"}, num=1, prefix="02_waypoint_01_", themed=None, no_fade=False,
                           output_path=str(animator.out_dir / "02_waypoint_01_X.mp4"))

    def write_plan(noted=parts, finished=True):
        live = live_plan.LivePlan(animator._live_plan(plan, noted).folder, noted, pictures=False)
        live.folder.mkdir(parents=True, exist_ok=True)
        (live.folder / "plan.json").write_text("{}", encoding="utf-8")
        (live.folder / "inputs.json").write_text(json.dumps(
            {"version": live_plan.VERSION, "inputs": live.inputs, "color": live.color}), encoding="utf-8")
        (live.folder / "02_waypoint_01_X.timing.json").write_text("new", encoding="utf-8")
        (live.folder / "02_waypoint_01_nofade").touch()
        if finished:
            live.finish()

    animator._plan_live = lambda *a: did.append("plan") or write_plan()
    monkeypatch.setattr(plan_recording, "record_plan", lambda folder, out, key: did.append("film") or [out])
    monkeypatch.setattr(pedestrian, "render_residential_leg_pydeck", lambda *a, **k: did.append("old recorder") or [a[2]])
    run = lambda: animator._run_leg(SimpleNamespace(leg_totals=[(1.0, 1.0)]), 0, plan, {}, [(34.0, 135.0)], "d")  # noqa: E731
    return SimpleNamespace(did=did, run=run, write_plan=write_plan, plan=plan, animator=animator)


def test_a_walk_with_a_current_plan_is_only_filmed(walk):
    walk.write_plan()
    assert walk.run() == [walk.plan.output_path]
    assert walk.did == ["film"]
    beside = {p.name for p in walk.animator.out_dir.iterdir()}
    assert "02_waypoint_01_X.timing.json" in beside and "02_waypoint_01_nofade" not in beside


@pytest.mark.parametrize("before", [
    None,
    {"noted": {"route_inputs": "b", live_plan.COLOR_PART: "red"}},
    {"noted": {"route_inputs": "a", live_plan.COLOR_PART: "blue"}},
    {"finished": False},
], ids=["no plan", "other inputs", "other color", "stopped while it was written"])
def test_an_old_or_half_written_plan_is_made_again_and_filmed(walk, before):
    if before is not None:
        walk.write_plan(**before)
    walk.run()
    assert walk.did == ["plan", "film"]


def test_a_failed_filming_says_why_without_the_map_key_and_is_recorded(walk, monkeypatch, caplog):
    def broken(*_a):
        raise ExceptionGroup("unhandled errors in a TaskGroup", [RuntimeError("no page at leg.html#pk.secret")])

    walk.write_plan()
    monkeypatch.setattr(plan_recording, "record_plan", broken)
    monkeypatch.setattr(route2vdo.logger, "propagate", True)
    with caplog.at_level(logging.WARNING):
        walk.run()
    assert walk.did == ["old recorder"]
    assert "no page at leg.html" in caplog.text and "pk.secret" not in caplog.text


def test_planning_again_leaves_the_cards_files_where_they_were(walk):
    themed = SimpleNamespace(sidecar="side.json", cards_path="cards.json", fingerprint="f", write_trace=lambda: None)
    themed.sidecar, themed.cards_path = (walk.animator.out_dir / name for name in ("side.json", "cards.json"))
    before = themed.sidecar, themed.cards_path
    walk.plan.themed = themed

    def make_plan(*_a):
        themed.sidecar = themed.cards_path = "elsewhere"
        walk.write_plan()

    walk.animator._plan_live = make_plan
    walk.run()
    assert (themed.sidecar, themed.cards_path) == before and walk.did == ["film"]


def test_a_recordings_own_plan_is_not_filmed(tmp_path, monkeypatch):
    from tests.test_live_plan import record

    parts = {"route_inputs": "a"}
    recorded = live_plan.LivePlan(tmp_path / "live", parts)
    record(tmp_path, monkeypatch, live=recorded)
    assert not recorded.is_current()
    recorded.finish()
    assert recorded.is_current()


def test_without_the_quick_browser_a_plan_uses_the_ordinary_one(monkeypatch):
    opened = []

    def opening(name, fails=False):
        @asynccontextmanager
        async def open_it(*_a, **_k):
            opened.append(name)
            if fails:
                raise RuntimeError("cannot start")
            yield name, 0
        return open_it

    async def use():
        async with browser.open_quick_page("a.html", ".", (10, 10)) as (page, _):
            return page

    monkeypatch.setattr(browser, "open_page", opening("ordinary"))
    monkeypatch.setattr(browser, "open_stepped_page", opening("quick"))
    assert asyncio.run(use()) == "quick" and opened == ["quick"]
    monkeypatch.setattr(browser, "open_stepped_page", opening("quick", fails=True))
    assert asyncio.run(use()) == "ordinary"
