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


# The timeline's own overlays (timeline editor, Phase 3): opacity, and an animation out as well as in.


def test_an_overlay_fades_out_before_its_end_and_slides_back_off():
    item = _item(y=20)
    item["picture"]["animOut"] = "fade"
    assert "fade=t=out:st=2.500:d=0.5:alpha=1" in _overlay_graph([item], 1.0, "null")
    item["picture"]["animOut"] = "slide"
    graph = _overlay_graph([item], 1.0, "null")
    assert "fade=t=out:st=2.500" in graph and "(-100-20)*max(0,1-(3.000-t)/0.5)" in graph


def test_a_short_overlay_shortens_its_animations_to_fit():
    item = _item("fade")
    item["end"] = 1.6
    item["picture"]["animOut"] = "fade"
    graph = _overlay_graph([item], 1.0, "null")
    assert "fade=t=in:st=1.000:d=0.3" in graph and "fade=t=out:st=1.300:d=0.3" in graph


def test_opacity_goes_on_the_picture():
    item = _item()
    item["picture"]["opacity"] = 0.4
    assert "colorchannelmixer=aa=0.4" in _overlay_graph([item], 1.0, "null")


def test_timeline_overlays_become_pictures_and_an_unreadable_one_is_left_out(tmp_path, monkeypatch):
    from PIL import Image
    from services.vdoprocessing import vdoexporter

    warned = []
    monkeypatch.setattr(vdoexporter, "warn_user", lambda *a: warned.append(a))
    Image.new("RGBA", (4, 4)).save(tmp_path / "ok.png")
    (tmp_path / "broken.png").write_bytes(b"no")
    base = {"start": 2.0, "end": 6.0, "x": 10, "y": 20, "width": 300, "height": 80}
    found = vdoexporter.overlay_pictures([
        {**base, "path": str(tmp_path / "ok.png"), "opacity": 0.5, "animIn": "slide", "animOut": "fade"},
        {**base, "path": str(tmp_path / "broken.png")},
        {**base, "path": str(tmp_path / "gone.png")},
    ])
    assert found == [{"start": 2.0, "end": 6.0, "picture": {
        "path": str(tmp_path / "ok.png"), "x": 10, "y": 20, "width": 300, "height": 80,
        "opacity": 0.5, "anim": "slide", "animOut": "fade"}}]
    assert warned == [("overlay", "broken.png"), ("overlay", "gone.png")]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_a_burn_with_an_animated_picture_ends_with_the_video(tmp_path):
    from PIL import Image

    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=320x180:r=10:d=2", str(tmp_path / "in.mp4")], check=True)
    Image.new("RGBA", (50, 20), (0, 255, 0, 255)).save(tmp_path / "card.png")
    item = {"start": 0.5, "end": 1.5, "picture": {"path": str(tmp_path / "card.png"), "x": 135, "y": 80,
                                                  "width": 50, "height": 20, "anim": "fade", "animOut": "fade"}}
    graph = _overlay_graph([item], 1.0, "null")
    done = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(tmp_path / "in.mp4"), "-i", item["picture"]["path"],
                           "-filter_complex", graph, "-map", "[v]", "-s", "64x36", str(tmp_path / "out.mp4")], timeout=30)
    assert done.returncode == 0
    probed = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(tmp_path / "out.mp4")],
                            capture_output=True, text=True, check=True)
    assert abs(float(probed.stdout) - 2.0) < 0.2


# A second video over the first (timeline editor, Phase 4).


def _video_item(path="b.mp4", **more):
    return {"start": 3.0, "end": 5.0, "picture": {"path": path, "x": 0, "y": 0, "width": 320, "height": 180,
                                                  "trimIn": 2.0, **more}}


def test_a_video_is_shifted_to_its_time_before_it_fades_and_is_never_looped():
    graph = _overlay_graph([_video_item(anim="fade")], 1.0, "null")
    assert "setpts=PTS-STARTPTS+3.000/TB,format=rgba,fade=t=in:st=3.000" in graph
    assert "loop" not in graph and "shortest" not in graph


def test_timeline_video_overlays_keep_their_place_in_the_source_and_an_unreadable_one_is_left_out(tmp_path, monkeypatch):
    from services.vdoprocessing import vdoexporter

    warned = []
    monkeypatch.setattr(vdoexporter, "warn_user", lambda *a: warned.append(a))
    monkeypatch.setattr(vdoexporter.VideoExporter, "_video_size",
                        staticmethod(lambda p: (320, 180) if str(p).endswith("ok.mp4") else None))
    base = {"kind": "video", "start": 2.0, "end": 6.0, "x": 10, "y": 20, "width": 640, "height": 360}
    found = vdoexporter.overlay_pictures([{**base, "path": "ok.mp4", "trimIn": 1.5}, {**base, "path": "broken.mp4"}])
    assert [(f["picture"]["path"], f["picture"]["trimIn"]) for f in found] == [("ok.mp4", 1.5)]
    assert warned == [("overlay", "broken.mp4")]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_a_faded_video_that_ends_early_shows_its_own_part_and_does_not_shorten_the_export(tmp_path):
    from PIL import Image
    from services.vdoprocessing.vdoexporter import VideoExporter

    def run(*args):
        subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True, timeout=60)

    run("-f", "lavfi", "-i", "color=c=red:s=320x180:r=10:d=8", "-pix_fmt", "yuv420p", str(tmp_path / "main.mp4"))
    # the source is blue for its first 2 s and green after: with trimIn 2 only green may show
    run("-f", "lavfi", "-i", "color=c=blue:s=320x180:r=10:d=2", "-f", "lavfi", "-i", "color=c=0x00ff00:s=320x180:r=10:d=4",
        "-filter_complex", "[0:v][1:v]concat=n=2", "-pix_fmt", "yuv420p", str(tmp_path / "b.mp4"))
    item = _video_item(str(tmp_path / "b.mp4"), animOut="fade")
    item["picture"].update(width=1920, height=1080)
    out = tmp_path / "out.mp4"
    VideoExporter.burn_subtitles(str(tmp_path / "main.mp4"), None, str(out), pictures=[item])

    def at(t):
        run("-ss", str(t), "-i", str(out), "-frames:v", "1", str(tmp_path / "f.png"))
        return Image.open(tmp_path / "f.png").convert("RGB").getpixel((160, 90))

    assert at(2.5)[0] > 200  # not yet
    assert at(3.2)[1] > 200 and at(3.2)[2] < 60  # its third second, not its first
    assert at(6.5)[0] > 200  # gone, and the video goes on
    probed = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                            capture_output=True, text=True, check=True)
    assert abs(float(probed.stdout) - 8.0) < 0.2


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_a_video_shows_up_to_its_very_last_frame(tmp_path):
    from PIL import Image
    from services.vdoprocessing.vdoexporter import VideoExporter

    def run(*args):
        subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True, timeout=60)

    run("-f", "lavfi", "-i", "color=c=red:s=320x180:r=30:d=10", "-pix_fmt", "yuv420p", "-bf", "0", str(tmp_path / "picture.mp4"))
    # as the stitched clips come: the picture starts a little after the sound, so no frame is on a round time
    run("-itsoffset", "0.023242", "-i", str(tmp_path / "picture.mp4"), "-f", "lavfi", "-t", "10", "-i", "sine",
        "-c:v", "copy", str(tmp_path / "main.mp4"))
    run("-f", "lavfi", "-i", "color=c=0x00ff00:s=320x180:r=30:d=12", "-pix_fmt", "yuv420p", str(tmp_path / "b.mp4"))
    halves = []
    for start, end, trim in ((2.0, 5.0, 1.0), (5.0, 8.0, 4.0)):  # one B-roll, split at 5 s
        item = _video_item(str(tmp_path / "b.mp4"))
        item.update(start=start, end=end)
        item["picture"].update(width=1920, height=1080, trimIn=trim)
        halves.append(item)
    out = tmp_path / "out.mp4"
    VideoExporter.burn_subtitles(str(tmp_path / "main.mp4"), None, str(out), pictures=halves)

    def frame(n):
        run("-i", str(out), "-vf", f"select=eq(n\\,{n})", "-frames:v", "1", str(tmp_path / "f.png"))
        return Image.open(tmp_path / "f.png").convert("RGB").getpixel((160, 90))

    assert frame(59)[0] > 200 and frame(60)[1] > 200  # from 2 s
    assert frame(149)[1] > 200 and frame(150)[1] > 200  # no gap where the two halves meet
    assert frame(239)[1] > 200 and frame(240)[0] > 200  # to its last frame, gone at 8 s


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_a_wipe_opens_left_to_right_and_closes_back(tmp_path):
    from PIL import Image

    def run(*args):
        subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True)

    Image.new("RGBA", (200, 40), (0, 255, 0, 255)).save(tmp_path / "card.png")
    item = {"start": 1.0, "end": 4.0, "picture": {"path": str(tmp_path / "card.png"), "x": 20, "y": 20, "width": 200, "height": 40,
                                                  "anim": "wipe", "animOut": "wipe"}}
    run("-f", "lavfi", "-i", "color=c=red:s=320x180:r=25:d=5", "-i", item["picture"]["path"],
        "-filter_complex", _overlay_graph([item], 1.0, "null"), "-map", "[v]", str(tmp_path / "out.mp4"))

    def width(t):
        run("-ss", str(t), "-i", str(tmp_path / "out.mp4"), "-frames:v", "1", str(tmp_path / "f.png"))
        row = Image.open(tmp_path / "f.png").convert("RGB").crop((0, 40, 320, 41)).getdata()
        green = [x for x, (r, g, _) in enumerate(row) if g > r]
        assert not green or abs(green[0] - 20) <= 2  # always from its left edge
        return len(green)

    assert width(0.8) == 0 and width(4.2) == 0
    assert 20 < width(1.12) < width(1.28) < 195  # opening
    assert abs(width(2.5) - 200) <= 3
    assert 195 > width(3.72) > width(3.88) > 20  # closing
