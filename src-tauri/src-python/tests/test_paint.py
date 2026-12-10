import shutil
import subprocess

import pytest

from services import paint
from services.addon_sdk import Clip
from services.hudtheme import cards, layout, model
from services.page_layout import side_by_side, validate_layout
from services.vdoprocessing.videopipeline import page_compose

GOOD = {"fill": {"color": "#ff0000", "color2": "#0000FF", "angle": 90}, "stroke": {"color": "#00ff00", "width": 10},
        "shadow": True, "tint": {"color": "#000000", "from": "bottom", "size": 0.5, "strength": 1}}
BAD = ["red", {"fill": {"color": "red"}}, {"fill": {"color": "#fff"}}, {"fill": {"color": "#ffffff", "angle": 400}},
       {"stroke": {"color": "#ffffff", "width": 41}}, {"stroke": {"color": "#ffffff"}}, {"shadow": "yes"},
       {"tint": {"color": "#ffffff", "from": "middle", "size": 0.5, "strength": 0.5}},
       {"tint": {"color": "#ffffff", "from": "top", "size": 2, "strength": 0.5}}]


@pytest.mark.parametrize("bad", BAD)
def test_bad_paint_fails_a_section_and_is_dropped_from_a_banner(bad):
    project = side_by_side()
    project["sections"][0]["paint"] = bad
    with pytest.raises(ValueError, match="section 'pic'"):
        validate_layout(project)
    assert layout.merge({}, {"custom1": {"paint": bad}})["custom1"].paint is None


def test_good_paint_and_background_are_kept_and_a_bad_background_is_refused():
    project = side_by_side()
    project["sections"][0]["paint"] = GOOD
    validate_layout(project)
    assert layout.merge({}, {"custom1": {"paint": GOOD}})["custom1"].paint == GOOD
    with pytest.raises(ValueError, match="background"):
        validate_layout({"pages": {"leg": {"sections": [], "background": {"color": "blue"}}}})


def test_a_painted_banner_takes_its_own_fill_and_edge():
    theme = model.load_theme("light")
    plain = layout.merge({}, {"custom1": {"w": 200, "h": 100, "items": []}})["custom1"]
    html = cards.custom_card(theme, plain._replace(paint={**GOOD, "shadow": False}), {}).html
    assert "linear-gradient(180deg,#ff0000,#0000FF)" in html and 'stroke="#00ff00"' in html
    assert "drop-shadow" not in html
    dark = cards.custom_card(theme, plain._replace(paint={"fill": {"color": "#000000"}}), {}).html
    assert "color:#FFFFFF" in dark  # the words follow the fill, or they vanish on it


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_a_painted_page_shows_background_outline_and_tint(tmp_path):
    from PIL import Image

    clip = tmp_path / "pic.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=640x360:r=10:d=1",
                    "-pix_fmt", "yuv420p", str(clip)], check=True)
    section = {"id": "pic", "kind": "pic", "x": 0.25, "y": 0.25, "w": 0.5, "h": 0.5, "z": 0,
               "paint": {"stroke": {"color": "#00ff00", "width": 30}, "shadow": True,
                         "tint": {"color": "#0000ff", "from": "bottom", "size": 0.5, "strength": 1}}}
    config = {"layout": {"pages": {"stop": {"sections": [section], "background": {"color": "#ffffff"}}}}}

    out = page_compose.compose([Clip(path=str(clip), kind="attraction", duration=1.0)], str(tmp_path), config)[0].path

    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", out, "-frames:v", "1", str(tmp_path / "f.png")], check=True)
    px = Image.open(tmp_path / "f.png").convert("RGB").getpixel
    assert min(px((10, 10))) > 230                                   # the page background
    assert px((320, 93))[1] > 180 and px((320, 93))[0] < 80          # the outline, inside the top edge
    assert px((320, 130))[0] > 200                                   # the picture
    assert px((320, 254))[2] > 180 and px((320, 254))[0] < 90        # the tint at the bottom
    assert max(px((320, 280))) < 250                                 # the shadow under the section
