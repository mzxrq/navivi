"""The live plan the leg recorder writes beside its clip: what the editor needs to play the walk itself."""

import itertools
import json
from pathlib import Path

import pytest

from services.vdoprocessing.pydeckrecorder import live_plan, stopby_pause
from services.vdoprocessing.pydeckrecorder.pedestrian import render_residential_leg_pydeck
from tests import leg_trace
from tests.test_leg_recorder_trace import LEG, _scenarios

KEY = "pk.secret-map-key"


def record(tmp_path, monkeypatch, name="plain", live=None, run="a", **extra):
    trace = leg_trace.Trace()
    leg_trace.install(monkeypatch, trace)
    monkeypatch.setattr(stopby_pause, "_card_numbers", itertools.count())
    out = tmp_path / run / "02_waypoint_01_Shrine.mp4"
    out.parent.mkdir(exist_ok=True)
    options = {**_scenarios(tmp_path)[name], **extra}
    options.pop("progress", None)
    produced = render_residential_leg_pydeck(
        list(LEG), "Shrine", str(out), fps=6, output_size=(640, 360), mapbox_key=KEY, live=live, **options)
    return trace, produced


def plan_of(folder):
    return json.loads((folder / "plan.json").read_text(encoding="utf-8"))


def inputs_of(folder):
    return json.loads((folder / "inputs.json").read_text(encoding="utf-8"))


def frames(trace):
    return [e for e in map(json.loads, trace.events) if e[0] == "frame"]


@pytest.mark.parametrize("name", ["plain", "first_leg_with_photos", "pip_stopby_and_cues", "themed_cards"])
def test_the_recorder_does_the_same_with_a_plan(tmp_path, monkeypatch, name):
    without, _ = record(tmp_path, monkeypatch, name, run="a")
    trace, _ = record(tmp_path, monkeypatch, name, live_plan.LivePlan(tmp_path / "live", {}), run="b")
    assert trace.events == without.events


def test_every_frame_knows_its_instructions(tmp_path, monkeypatch):
    trace, _ = record(tmp_path, monkeypatch, "pip_stopby_and_cues", live_plan.LivePlan(tmp_path / "live", {}))
    plan, written = plan_of(tmp_path / "live"), frames(trace)
    assert len(plan["frames"]) == len(written)
    same_picture = [(a == b, x == y) for (a, b), (x, y) in
                    zip(zip(written, written[1:]), zip(plan["frames"], plan["frames"][1:]))]
    assert any(held for held, _ in same_picture)
    assert all(same_count for held, same_count in same_picture if held)
    assert max(plan["frames"]) <= len(plan["calls"])
    assert not any("requestAnimationFrame(() => requestAnimationFrame(resolve))" in c.get("js", "") for c in plan["calls"])


def test_what_the_page_is_told(tmp_path, monkeypatch):
    live = live_plan.LivePlan(tmp_path / "live", {"route_inputs": "a", "kw.walker_color": "b"})
    record(tmp_path, monkeypatch, "first_leg_with_photos", live, walker_color=[1, 2, 3])
    plan = plan_of(tmp_path / "live")
    assert (plan["fps"], plan["size"], plan["color"], plan["gradient"]) == (6, [640, 360], [1, 2, 3], False)
    noted = inputs_of(tmp_path / "live")
    assert (noted["version"], noted["inputs"]) == (live_plan.VERSION, {"route_inputs": "a"})  # not the color
    assert noted["shape"] == {"fps": 6, "size": [640, 360], "frames": len(plan["frames"]), "clips": plan["clips"]}
    text = json.dumps(plan)
    assert "127.0.0.1" not in text and "live://" in text


def test_a_walk_in_height_colors_says_so(tmp_path, monkeypatch):
    record(tmp_path, monkeypatch, "pip_stopby_and_cues", live_plan.LivePlan(tmp_path / "live", {}))
    assert plan_of(tmp_path / "live")["gradient"] is True


def test_each_stopby_pause_starts_a_clip(tmp_path, monkeypatch):
    trace, produced = record(tmp_path, monkeypatch, "pip_stopby_and_cues", live_plan.LivePlan(tmp_path / "live", {}))
    clips = plan_of(tmp_path / "live")["clips"]
    assert [c["file"] for c in clips] == [Path(p).name for p in produced] and len(clips) == 3
    kinds = [json.loads(e)[0] for e in trace.events]
    assert [c["start"] for c in clips] == [kinds[:i].count("frame") for i, kind in enumerate(kinds) if kind == "clip"]


def test_the_map_key_is_in_no_file(tmp_path, monkeypatch):
    record(tmp_path, monkeypatch, "first_leg_with_photos", live_plan.LivePlan(tmp_path / "live", {}))
    files = [f for f in (tmp_path / "live").rglob("*") if f.is_file()]
    assert {"leg.html", "plan.json"} < {f.name for f in files}  # and the photos
    assert not any(KEY.encode() in f.read_bytes() for f in files)
    page = (tmp_path / "live" / "leg.html").read_text(encoding="utf-8")
    assert "location.hash" in page and "event.source === parent" in page
    assert page.index("Content-Security-Policy") < page.index("<script")


def test_plan_only_takes_no_pictures(tmp_path, monkeypatch):
    record(tmp_path, monkeypatch, "pip_stopby_and_cues", live_plan.LivePlan(tmp_path / "live", {}))
    trace, _ = record(tmp_path, monkeypatch, "pip_stopby_and_cues",
                      live_plan.LivePlan(tmp_path / "only", {}, pictures=False), run="b")
    kinds = {json.loads(e)[0] for e in trace.events}
    assert not kinds & {"frame", "clip"}
    assert plan_of(tmp_path / "only") == plan_of(tmp_path / "live")
    assert not list((tmp_path / "b").glob("*.mp4"))


def test_a_failed_recording_leaves_the_old_plan(tmp_path, monkeypatch):
    live = tmp_path / "live"
    record(tmp_path, monkeypatch, live=live_plan.LivePlan(live, {"route_inputs": "old"}))

    async def broken(self, **_):
        raise RuntimeError("the browser went away")

    monkeypatch.setattr(leg_trace.FakePage, "screenshot", broken)
    with pytest.raises(RuntimeError):
        record(tmp_path, monkeypatch, live=live_plan.LivePlan(live, {"route_inputs": "new"}), run="b")
    assert inputs_of(live)["inputs"] == {"route_inputs": "old"}


def test_a_full_disk_does_not_stop_the_recording(tmp_path, monkeypatch):
    def full(*_a, **_k):
        raise OSError("No space left on device")

    monkeypatch.setattr(live_plan.shutil, "copytree", full)
    _, produced = record(tmp_path, monkeypatch, live=live_plan.LivePlan(tmp_path / "live", {}))
    assert len(produced) == 1 and not (tmp_path / "live").exists()


def test_plan_only_draws_no_flight(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from services.vdoprocessing.route2vdo import RouteAnimator

    drawn = []
    animator = RouteAnimator.__new__(RouteAnimator)
    animator.config = {"only_leg_file": 2}
    animator.out_dir = tmp_path
    animator.spatial_renderer = SimpleNamespace(
        mode_speed_kmh={}, legs=SimpleNamespace(render_waypoints=lambda legs, fps: drawn.append(legs) or ["flight.mp4"]))
    flight = {"lats": [35.0, 36.0], "lons": [135.0, 136.0], "labels": ["A", "B"], "mode": "airplane"}
    assert animator._render_residential_pydeck([flight], 24) == ["flight.mp4"]
    animator.config["live_only"] = True
    assert animator._render_residential_pydeck([flight], 24) == [] and len(drawn) == 1


def test_a_page_layouts_walk_has_no_plan(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from services.vdoprocessing import route2vdo

    monkeypatch.setenv("NAVIVI_CACHE_DIR", str(tmp_path / "cache"))
    animator = SimpleNamespace(config={"res_route_path": str(tmp_path / "trip" / "job_config.json")})
    make = lambda: route2vdo.RouteAnimator._live_plan(animator, SimpleNamespace(num=3), {})  # noqa: E731
    assert make().folder.name == "03" and make().folder.parent.name.startswith("trip-")
    monkeypatch.setattr(route2vdo, "sections_for", lambda _config, _scene: [{"name": "map"}])
    assert make() is None


def test_each_project_has_its_own_folder(tmp_path, monkeypatch):
    from services.projectfiles import live_cache_dir

    monkeypatch.setenv("NAVIVI_CACHE_DIR", str(tmp_path / "cache"))
    a, b = live_cache_dir(tmp_path / "x" / "trip"), live_cache_dir(tmp_path / "y" / "trip")
    assert a != b and a.parent == b.parent == tmp_path / "cache" / "live"
    assert a.name.startswith("trip-") and a == live_cache_dir(str(tmp_path / "x" / "trip"))


def _animator(tmp_path, monkeypatch, **config):
    from services.vdoprocessing import route2vdo

    monkeypatch.setenv("NAVIVI_CACHE_DIR", str(tmp_path / "cache"))
    animator = object.__new__(route2vdo.RouteAnimator)
    animator.config = {"res_route_path": str(tmp_path / "trip" / "job_config.json"), **config}
    animator.out_dir = tmp_path / "trip" / "route"
    animator.out_dir.mkdir(parents=True)
    animator._mapbox_token = lambda: None
    return animator


def test_a_walk_without_a_video_keeps_its_notes_beside_its_plan(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from services.projectfiles import live_cache_dir
    from services.vdoprocessing.pydeckrecorder import pedestrian

    animator = _animator(tmp_path, monkeypatch, live_only=True)

    def record(latlon, label, output, themed, live, end_view_path, **_):
        folder = Path(output).parent
        live.folder.mkdir(parents=True)
        (folder / Path(output).name.replace(".mp4", ".timing.json")).write_text("{}", encoding="utf-8")
        Path(end_view_path).write_text('{"zoom": 15}', encoding="utf-8")
        return [output, output.replace(".mp4", "_cont2.mp4")]

    monkeypatch.setattr(pedestrian, "render_residential_leg_pydeck", record)
    plan = SimpleNamespace(num=1, prefix="02_waypoint_01_", output_path="02_waypoint_01_X.mp4", themed=None, no_fade=True,
                           kwargs={"end_view_path": "x"}, connected_ids=["pond"], dest_id="b")
    animator._plan_live(plan, [(35.0, 135.0), (35.1, 135.1)], "X", {}, None)
    folder = live_cache_dir(tmp_path / "trip") / "01"
    assert {p.name for p in folder.iterdir()} == {
        "02_waypoint_01_X.timing.json", "02_waypoint_01_endview.json", "02_waypoint_01_nofade", "02_waypoint_01_pieces.json"}
    pieces = json.loads((folder / "02_waypoint_01_pieces.json").read_text(encoding="utf-8"))
    assert pieces == {"leg": 1, "pieces": [{"file": "02_waypoint_01_X.mp4", "target_waypoint_id": "pond"},
                                           {"file": "02_waypoint_01_X_cont2.mp4", "target_waypoint_id": "b"}]}
    assert list(animator.out_dir.iterdir()) == []


def test_a_walk_opens_where_the_one_before_it_ends_now(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from services.projectfiles import live_cache_dir

    animator = _animator(tmp_path, monkeypatch)
    recorded = animator.out_dir / "02_waypoint_01_endview.json"
    plan = SimpleNamespace(num=1, prefix="02_waypoint_01_", kwargs={"end_view_path": str(recorded)})
    folder = live_cache_dir(tmp_path / "trip") / "01"
    folder.mkdir(parents=True)
    (folder / "02_waypoint_01_endview.json").write_text("{}", encoding="utf-8")
    assert animator._end_view(plan) == str(recorded)  # the plan is of the recorded walk
    (folder / "draft.json").write_text("{}", encoding="utf-8")
    assert animator._end_view(plan) == str(folder / "02_waypoint_01_endview.json")
    assert animator._end_view(SimpleNamespace(num=1, prefix="02_waypoint_01_", kwargs={})) is None


def test_a_plan_alone_needs_no_flat_map_pictures(monkeypatch, tmp_path):
    import pandas as pd

    from services.mapfetcher import maptile

    monkeypatch.setattr(maptile, "fetch_mosaic", lambda *a, **k: pytest.fail("downloaded a map picture"))
    downloader = object.__new__(maptile.TileDownloader)
    downloader.provider, downloader.extents_only = {}, True
    path = tmp_path / "map.png"
    box = {"min_lon": 135.0, "min_lat": 33.0, "max_lon": 135.2, "max_lat": 33.1}
    _, extent, size = downloader.fetch_overview_image(box, str(path))
    assert size == (1920, 1080) and not path.exists()
    assert (extent[1] - extent[0]) / (extent[3] - extent[2]) == pytest.approx(16 / 9, rel=0.01)
    walk = pd.DataFrame({"latitude": [33.0, 33.01], "longitude": [135.0, 135.01]})
    west, east, south, north = downloader.fetch_residential_chunk(walk, str(path))
    assert west < 135.0 * 111319.49 < 135.01 * 111319.49 < east and south < north and not path.exists()


def test_a_walk_does_not_ask_for_the_overviews_picture(tmp_path, monkeypatch):
    animator = _animator(tmp_path, monkeypatch)
    monkeypatch.setattr(animator, "_render_residential_pydeck", lambda *_: ["walk"])
    assert animator.render(str(tmp_path / "none.png"), [], [], [], res_sequence=[{}], render_mode="residential") == ["walk"]
    with pytest.raises(FileNotFoundError):
        animator.render(str(tmp_path / "none.png"), [], [], [], render_mode="overview")
