"""User-made banners on attraction clips (hudtheme/clip_card.banner_pictures, timeline_step._stop_banner_items)."""

import json
from types import SimpleNamespace

from PIL import Image

from services.hudtheme import clip_card
from services.vdoprocessing.videopipeline.timeline_step import _TrackBuilder

BANNERS = {"theme": "sea", "layout": {
    "custom1": {"on": "stops", "anchor": "bottom-left", "w": 300, "h": 60, "anim": "fade", "items": [
        {"type": "stop_number", "x": 0, "y": 0, "w": 0.2, "h": 1},
        {"type": "counter", "source": "distance_left", "x": 0.3, "y": 0, "w": 0.6, "h": 1}]},
    "custom2": {"w": 300, "h": 60, "items": [{"type": "text", "text": "legs only", "x": 0, "y": 0, "w": 1, "h": 1}]}}}


def _project(tmp_path):
    (tmp_path / "hud.json").write_text(json.dumps(BANNERS), encoding="utf-8")
    return tmp_path


def test_only_banners_meant_for_stops_are_drawn_beside_the_place_card(tmp_path):
    found = clip_card.banner_pictures(_project(tmp_path), "2", "walking", None, (1920, 1080))

    assert [b["name"] for b in found] == ["custom1"]
    assert found[0]["anim"] == "fade" and (tmp_path / found[0]["path"]).is_file()
    assert found[0]["y"] > 600  # anchored at the bottom of the 1080-high frame
    with Image.open(tmp_path / found[0]["path"]) as picture:
        assert picture.size == (found[0]["width"], found[0]["height"])


def test_a_classic_project_has_no_banners(tmp_path):
    assert clip_card.banner_pictures(tmp_path, "2", "walking", None, (1920, 1080)) == []


def test_a_stops_banner_rides_the_clip_as_a_picture_item(tmp_path):
    project = _project(tmp_path)
    builder = SimpleNamespace(project_dir=str(project), run_waypoints=[{"id": "a", "name": "A"}, {"id": "b", "name": "B"}])

    items = _TrackBuilder._stop_banner_items(builder, str(project / "04_attraction_01_x.mp4"), 1, 7.0)

    assert len(items) == 1 and items[0]["end"] == 7.0 and items[0]["picture"]["anim"] == "fade"
    assert items[0]["picture"]["text"] == items[0]["title"]["text"]  # so the exporter draws the picture
