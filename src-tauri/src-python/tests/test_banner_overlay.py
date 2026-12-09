import shutil
import subprocess
import pytest

from services.vdoprocessing.vdoexporter import _overlay_graph


def _item(anim=None, y=900):
    picture = {"path": "x.png", "x": 100, "y": y, "width": 200, "height": 100, **({"anim": anim} if anim else {})}
    return {"start": 1.0, "end": 3.0, "picture": picture}


def test_a_plain_picture_graph_is_unchanged():
    graph = _overlay_graph([_item()], 1.0, "null")
    assert "fade" not in graph and "overlay=100:900:" in graph


def test_a_banner_that_comes_in_fades_and_a_slide_moves():
    assert "fade=t=in:st=1.000" in _overlay_graph([_item("fade")], 1.0, "null")
    graph = _overlay_graph([_item("slide", y=900)], 1.0, "null")
    assert "fade=t=in" in graph and "(1080-900)" in graph  # from beyond the bottom edge
    assert "(-100-20)" in _overlay_graph([_item("slide", y=20)], 1.0, "null")  # from above the top edge


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_a_banner_crosses_the_edge_of_a_half_and_fades_in(tmp_path):
    from PIL import Image

    def run(*args):
        subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True)

    run("-f", "lavfi", "-i", "color=c=red:s=320x180:r=10:d=3", str(tmp_path / "left.mp4"))
    run("-f", "lavfi", "-i", "color=c=blue:s=160x180:r=10:d=3", str(tmp_path / "right.mp4"))
    run("-i", str(tmp_path / "left.mp4"), "-i", str(tmp_path / "right.mp4"), "-filter_complex",
        "[0:v]crop=160:180:0:0[l];[l][1:v]hstack[b]", "-map", "[b]", str(tmp_path / "page.mp4"))
    Image.new("RGBA", (50, 20), (0, 255, 0, 255)).save(tmp_path / "card.png")
    item = {"start": 1.0, "end": 3.0, "picture": {"path": str(tmp_path / "card.png"), "x": 135, "y": 80,
                                                   "width": 50, "height": 20, "anim": "fade"}}
    graph = _overlay_graph([item], 1.0, "null")  # factor 1: a 180-high video, 1080-px coordinates
    run("-i", str(tmp_path / "page.mp4"), "-i", item["picture"]["path"], "-filter_complex", graph, "-map", "[v]",
        "-t", "3", str(tmp_path / "out.mp4"))

    def at(t, x):
        run("-ss", str(t), "-i", str(tmp_path / "out.mp4"), "-frames:v", "1", str(tmp_path / "f.png"))
        return Image.open(tmp_path / "f.png").convert("RGB").getpixel((x, 90))

    assert at(0.5, 140)[1] < 20  # not there yet
    assert at(2.5, 140)[1] > 230 and at(2.5, 180)[1] > 230  # whole, over both the red half and the blue half
    assert 20 < at(1.2, 140)[1] < 230  # on its way in
