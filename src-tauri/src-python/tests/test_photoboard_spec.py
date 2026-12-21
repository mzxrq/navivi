import json

from PIL import Image

from services import tuning
from services.photoboard.model import layers_json, read_board
from services.photoboard.spec import board_spec


def project(tmp_path, photos: list, settings: dict | None = None):
    """A tmp project with one stop per entry of `photos` (True = has a tiny photo)."""
    img = tmp_path / "p.png"
    Image.new("RGB", (40, 30), (120, 160, 90)).save(img)
    stops = [{"label": f"s{i}", "lat": 34.0 + i * 0.01, "lng": 135.0, "popup_image": str(img) if has else None} for i, has in enumerate(photos)]
    cfg = tmp_path / "job_config.json"
    cfg.write_text(json.dumps({
        "project_name": "p", "directory_path": str(tmp_path), "waypoints": stops,
        "settings": {"outro_style": "scrapbook", "outro_route_info": False, **(settings or {})},
    }), encoding="utf-8")
    return cfg


def pieces(spec):
    p = spec["pieces"]
    return len(p["photos"]), len(p["trails"]), p["stamp"][0]["src"].startswith("data:image/png;base64,")


def test_three_photo_stops_give_three_photos_three_walks_and_a_stamp(tmp_path):
    spec = board_spec(project(tmp_path, [True] * 3))
    assert pieces(spec) == (3, 3, True)
    assert all(walk for walk in spec["pieces"]["trails"])
    assert spec["layers"] == layers_json(read_board({}))
    assert spec["size"] == [1920, 1080] and spec["background"].startswith("data:image/png")


def test_a_stop_without_a_photo_has_no_polaroid_and_no_walk_into_it(tmp_path):
    assert pieces(board_spec(project(tmp_path, [True, False, True]))) == (2, 2, True)


def test_one_photo_still_has_a_walk_into_the_stamp(tmp_path):
    assert pieces(board_spec(project(tmp_path, [True]))) == (1, 1, True)


def test_more_stops_than_the_cap_are_cut_as_today(tmp_path):
    n = tuning.OUTRO_MAX_CARDS
    assert pieces(board_spec(project(tmp_path, [True] * (n + 2))))[:2] == (n, n)


def test_twelve_stops_shorten_the_walk_unless_the_user_set_it(tmp_path):
    layers = board_spec(project(tmp_path, [True] * 12))["layers"]
    walk = 6.0 / 12
    assert layers["trails"]["duration"] == walk and layers["trails"]["gap"] == layers["photos"]["gap"] == 0.175 + walk
    assert layers["trails"]["start"] == layers["photos"]["start"] + 0.175
    mine = {"photo_board": {"layers": {"trails": {"duration": 2.0}}}}
    layers = board_spec(project(tmp_path, [True] * 12, mine))["layers"]
    assert layers["trails"]["duration"] == 2.0 and layers["trails"]["gap"] == 0.175 + walk


def test_the_footer_is_empty_without_a_logo(tmp_path, monkeypatch):
    from services.vdoprocessing import outrocard

    monkeypatch.setattr(outrocard, "_logo_plate", lambda *a, **k: None)
    assert board_spec(project(tmp_path, [True]))["pieces"]["powered_by"] == {"footer": [], "center": []}


def test_the_footer_is_the_logo_plate_48_px_high_at_the_bottom_centre(tmp_path, monkeypatch):
    from services.vdoprocessing import outrocard

    monkeypatch.setattr(outrocard, "_logo_plate", lambda *a, **k: Image.new("RGBA", (400, 100), (255, 0, 0, 255)))
    (foot,) = board_spec(project(tmp_path, [True]))["pieces"]["powered_by"]["footer"]
    assert (foot["w"], foot["h"], foot["x"], foot["y"]) == (192, 48, 960, 1080 - 24 - 24)


def test_the_cli_mode_prints_one_json_result(tmp_path):
    import subprocess
    import sys

    cfg = project(tmp_path, [True, True])
    done = subprocess.run([sys.executable, "main.py", str(cfg), "photo-board-spec"], capture_output=True, text=True, encoding="utf-8")
    out = json.loads(done.stdout)
    assert out["success"] is True and len(out["spec"]["pieces"]["photos"]) == 2
