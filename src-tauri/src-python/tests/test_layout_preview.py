import base64
import io
import json
import shutil

import pytest
from PIL import Image

from services.cli.scene_commands import run_scene_action


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_the_preview_draws_the_unsaved_layout_over_the_projects_photo_with_its_banner(tmp_path):
    Image.new("RGB", (400, 300), (255, 0, 0)).save(tmp_path / "photo.png")
    (tmp_path / "job_config.json").write_text(json.dumps({"waypoints": [{"images": ["photo.png"]}]}), encoding="utf-8")
    layout = {"pages": {"stop": {"background": {"color": "#00ff00"}, "sections": [
        {"id": "pic", "kind": "pic", "x": 0.25, "y": 0.25, "w": 0.5, "h": 0.5, "z": 0}]}}}
    hud = {"theme": "light", "layout": {"custom1": {"on": "stops", "x": 16, "y": 14, "w": 200, "h": 60, "items": [],
                                                    "paint": {"fill": {"color": "#0000ff"}}}}}

    reply = run_scene_action("layout_preview", {"job_config": str(tmp_path / "job_config.json"), "page": "stop",
                                                "layout": layout, "hud": hud})

    assert reply["success"], reply
    image = Image.open(io.BytesIO(base64.b64decode(reply["image"].split(",", 1)[1]))).convert("RGB")
    assert image.size == (960, 540)
    r, g, b = image.getpixel((480, 270))
    assert r > 200 and g < 60                       # the project's photo in its section
    assert image.getpixel((900, 500))[1] > 200      # the background
    assert image.getpixel((120, 50))[2] > 180       # the banner


def test_a_layout_the_video_would_refuse_is_reported(tmp_path):
    (tmp_path / "job_config.json").write_text("{}", encoding="utf-8")
    bad = {"pages": {"leg": {"sections": [{"id": "a", "kind": "nope"}]}}}
    reply = run_scene_action("layout_preview", {"job_config": str(tmp_path / "job_config.json"), "page": "leg", "layout": bad})
    assert not reply["success"] and "kind" in reply["error"]


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_the_preview_shows_the_banners_of_the_stop_kind_asked_for(tmp_path):
    (tmp_path / "job_config.json").write_text("{}", encoding="utf-8")
    hud = {"theme": "light", "layout": {"custom1": {"on": "stops", "kinds": ["stopby"], "x": 16, "y": 14, "w": 200,
                                                    "h": 60, "items": [], "paint": {"fill": {"color": "#0000ff"}}}}}

    def pixel(kind):
        reply = run_scene_action("layout_preview", {"job_config": str(tmp_path / "job_config.json"), "page": "stop",
                                                    "hud": hud, "kind": kind})
        assert reply["success"], reply
        image = Image.open(io.BytesIO(base64.b64decode(reply["image"].split(",", 1)[1]))).convert("RGB")
        return image.getpixel((120, 50))

    assert pixel("stopby")[2] > 180 and pixel("stopby")[0] < 60
    assert not (pixel("normal")[2] > 180 and pixel("normal")[0] < 60)
