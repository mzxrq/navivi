"""A clean leg's cards ride on its timeline entries (timeline_step._leg_cards)."""

import json
from pathlib import Path

from tests.timeline_helpers import timeline_of

CARD = {"name": "leg_rail", "by": "share", "states": {"0": "02_waypoint_10_x_leg_rail_0.png"},
        "x": 10, "y": 20, "width": 30, "height": 40, "anim": "none"}


def _touch(p: Path) -> str:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x")
    return str(p)


def _tracks(tmp_path, legs, cards_numbers):
    (tmp_path / "job_config.json").write_text(json.dumps({"waypoints": [{"id": "a"}, {"id": "b"}]}), encoding="utf-8")
    route = tmp_path / "assets/video/route"
    videos = [_touch(route / name) for name in legs]
    for n in cards_numbers:
        trace = {"seconds": [0, 5, 9], "clip_starts": [0.0, 5.0]}
        (route / f"02_waypoint_{n:02d}_x.cards.json").write_text(
            json.dumps({"version": 1, "cards": [CARD], "trace": trace}), encoding="utf-8")
    path = timeline_of(video_paths=videos, attraction_videos=[], final_videos=videos, project_dir=str(tmp_path))
    return {Path(t["file_path"]).name: t for t in json.loads(Path(path).read_text(encoding="utf-8"))["video_tracks"]}


def test_every_clip_of_a_clean_leg_carries_its_cards_and_where_it_starts_in_the_trace(tmp_path):
    tracks = _tracks(tmp_path, ["02_waypoint_01_x.mp4", "02_waypoint_10_x.mp4", "02_waypoint_10_x_cont2.mp4"], [10])
    first, second = tracks["02_waypoint_10_x.mp4"], tracks["02_waypoint_10_x_cont2.mp4"]

    assert (first["clip_start"], second["clip_start"]) == (0.0, 5.0)
    card = first["cards"][0]
    assert card["trace"].endswith("02_waypoint_10_x.cards.json") and Path(card["trace"]).is_file()
    assert Path(card["states"]["0"]).is_absolute() and card["states"]["0"].endswith(CARD["states"]["0"])
    assert {k: card[k] for k in ("name", "by", "x", "y", "width", "height")} == {k: CARD[k] for k in ("name", "by", "x", "y", "width", "height")}
    assert (card["anim"], second["cards"][0]["anim"]) == ("fade", "none")  # the boxes come up once per leg
    assert {**second["cards"][0], "anim": "fade"} == card
    assert "cards" not in tracks["02_waypoint_01_x.mp4"]  # stop 1 is not stop 10


def test_a_leg_without_a_card_file_has_no_cards_key(tmp_path):
    tracks = _tracks(tmp_path, ["02_waypoint_01_x.mp4"], [])

    assert "cards" not in tracks["02_waypoint_01_x.mp4"] and "clip_start" not in tracks["02_waypoint_01_x.mp4"]
