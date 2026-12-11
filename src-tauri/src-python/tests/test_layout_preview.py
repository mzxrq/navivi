import base64
import io
import json
import shutil

import pytest
from PIL import Image

from services.cli.scene_commands import run_scene_action
from services.page_layout import validate_layout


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


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_a_project_with_nothing_yet_previews_a_stand_in_photo_beside_a_blank_map(tmp_path):
    sections = [{"id": "pic", "kind": "pic", "x": 0, "y": 0, "w": 0.5, "h": 1, "z": 0},
                {"id": "leg", "kind": "leg_video", "x": 0.5, "y": 0, "w": 0.5, "h": 1, "z": 0}]

    reply = run_scene_action("layout_preview", {"job_config": str(tmp_path / "job_config.json"), "page": "leg",
                                                "layout": {"pages": {"leg": {"sections": sections}}}})

    assert reply["success"], reply
    image = Image.open(io.BytesIO(base64.b64decode(reply["image"].split(",", 1)[1]))).convert("RGB")
    sky, land = image.getpixel((40, 40)), image.getpixel((900, 480))
    assert sky[2] > 200 and sky[0] < 200           # the stand-in landscape
    assert min(land) > 200                         # the blank map


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_a_sections_crop_chooses_which_part_of_the_picture_stays_in_frame(tmp_path):
    photo = Image.new("RGB", (1600, 900), (255, 0, 0))
    photo.paste((0, 0, 255), (800, 0, 1600, 900))  # red left, blue right
    photo.save(tmp_path / "photo.png")
    (tmp_path / "job_config.json").write_text(json.dumps({"waypoints": [{"images": ["photo.png"]}]}), encoding="utf-8")

    def middle(crop):
        section = {"id": "pic", "kind": "pic", "x": 0, "y": 0, "w": 0.25, "h": 1, "z": 0, **({"crop": crop} if crop else {})}
        reply = run_scene_action("layout_preview", {"job_config": str(tmp_path / "job_config.json"), "page": "stop",
                                                    "layout": {"pages": {"stop": {"sections": [section]}}}})
        assert reply["success"], reply
        image = Image.open(io.BytesIO(base64.b64decode(reply["image"].split(",", 1)[1]))).convert("RGB")
        return image.getpixel((120, 270))

    assert middle({"x": 0, "y": 0.5, "zoom": 1})[0] > 200
    assert middle({"x": 1, "y": 0.5, "zoom": 1})[2] > 200


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_the_picture_a_section_is_cropped_from_can_be_asked_for(tmp_path):
    reply = run_scene_action("layout_preview", {"job_config": str(tmp_path / "job_config.json"), "page": "leg",
                                                "source": "leg_video"})
    assert reply["success"], reply
    assert Image.open(io.BytesIO(base64.b64decode(reply["image"].split(",", 1)[1]))).size == (960, 540)


@pytest.mark.parametrize("crop", [{"x": 2, "y": 0, "zoom": 1}, {"x": 0, "y": 0, "zoom": 9}, {"x": 0, "y": 0}, "left"])
def test_a_crop_out_of_range_is_refused(crop):
    section = {"id": "a", "kind": "pic", "x": 0, "y": 0, "w": 1, "h": 1, "crop": crop}
    with pytest.raises(ValueError, match="crop"):
        validate_layout({"sections": [section]})


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_a_leg_map_set_to_fit_inside_fills_its_half_as_the_render_does(tmp_path):
    section = {"id": "leg", "kind": "leg_video", "x": 0.5, "y": 0, "w": 0.5, "h": 1, "z": 0, "fit": "contain"}

    reply = run_scene_action("layout_preview", {"job_config": str(tmp_path / "job_config.json"), "page": "leg",
                                                "layout": {"pages": {"leg": {"sections": [section]}}}})

    assert reply["success"], reply
    image = Image.open(io.BytesIO(base64.b64decode(reply["image"].split(",", 1)[1]))).convert("RGB")
    assert min(image.getpixel((720, 20))) > 200 and min(image.getpixel((720, 520))) > 200  # no black bars
