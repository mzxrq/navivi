import json
import shutil
import subprocess
from pathlib import Path

import pytest

from services.addon_sdk import Clip
from services.ffconcat import concat_entry
from services.page_layout import side_by_side
from services.vdoprocessing.videopipeline import page_compose


def _clips(kinds):
    return [Clip(path=f"{k}{i}.mp4", kind=k, duration=1.0) for i, k in enumerate(kinds)]


def test_a_leg_holds_the_last_picture_before_it_and_a_stop_the_last_leg():
    clips = _clips(["overview", "attraction", "route", "attraction", "route"])

    found = {i: holds for i, _, holds in page_compose.plan(clips, side_by_side()["sections"])}

    assert 0 not in found  # the overview stays full frame
    assert found[1] == {"leg": (2, "first")}  # no leg before it: the next one's first frame
    assert found[2] == {"pic": (1, "last")}
    assert found[3] == {"leg": (2, "last")}
    assert found[4] == {"pic": (3, "last")}


def test_a_kind_with_no_section_is_left_alone_and_nothing_to_hold_is_black():
    only_legs = [s for s in side_by_side()["sections"] if s["kind"] == "leg_video"]
    assert [i for i, *_ in page_compose.plan(_clips(["attraction", "route"]), only_legs)] == [1]
    assert page_compose.plan(_clips(["route"]), side_by_side()["sections"])[0][2] == {"pic": None}


def test_no_sections_means_the_clips_come_back_untouched(tmp_path):
    clips = _clips(["route"])
    assert page_compose.compose(clips, str(tmp_path), {}) is clips


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_side_by_side_puts_each_clip_in_its_half(tmp_path):
    from PIL import Image

    def make(name, color):
        path = tmp_path / name
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={color}:s=320x180:r=10:d=1",
                        "-pix_fmt", "yuv420p", str(path)], check=True)
        return str(path)

    pic, leg = make("pic.mp4", "red"), make("leg.mp4", "blue")
    clips = [Clip(path=pic, kind="attraction", duration=1.0), Clip(path=leg, kind="route", duration=1.0)]

    out = page_compose.compose(clips, str(tmp_path), {"layout": side_by_side()})

    assert out[0].path != pic and out[0].duration == 1.0 and out[1].path != leg
    for clip, (_left, _right) in zip(out, [("red", "blue"), ("red", "blue")]):
        frame = tmp_path / "f.png"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", clip.path, "-frames:v", "1", str(frame)], check=True)
        image = Image.open(frame).convert("RGB")
        assert image.size == (320, 180)
        r, _, b = image.getpixel((40, 90))
        r2, _, b2 = image.getpixel((280, 90))
        assert r > 200 and b < 80 and b2 > 200 and r2 < 80  # red left, blue right, whichever clip plays


def _leg_with_banner(tmp_path, anim="none", pieces=None):
    """A 2 s green leg clip beside a banner sidecar: a red picture while the walker is under half way, blue after."""
    from PIL import Image

    leg = tmp_path / "02_waypoint_01_leg.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=green:s=320x180:r=10:d=2",
                    "-pix_fmt", "yuv420p", str(leg)], check=True)
    for name, color in (("red", (255, 0, 0, 255)), ("blue", (0, 0, 255, 255))):
        Image.new("RGBA", (240, 120), color).save(tmp_path / f"{name}.png")
    (tmp_path / "02_waypoint_01_banners.json").write_text(json.dumps({
        "banners": [{"name": "custom1", "states": {"0": "red.png", "50": "red.png", "100": "blue.png"},
                     "x": 600, "y": 300, "width": 240, "height": 120, "anim": anim}],
        "trace": {"seconds": [0.0, 1.0], "share": [0.1, 0.9]}}), encoding="utf-8")
    if pieces:
        (tmp_path / "02_waypoint_01_pieces.json").write_text(json.dumps({"pieces": pieces}), encoding="utf-8")
    return leg


def _pixel(tmp_path, video, t, xy):
    from PIL import Image

    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(t), "-i", str(video), "-frames:v", "1",
                    str(tmp_path / "px.png")], check=True)
    return Image.open(tmp_path / "px.png").convert("RGB").getpixel(xy)


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_a_banner_follows_the_walked_share_over_the_composed_frame(tmp_path):
    leg = _leg_with_banner(tmp_path)
    clips = [Clip(path=str(leg), kind="route", duration=2.0)]

    out = page_compose.compose(clips, str(tmp_path), {"layout": side_by_side()})

    r, g, b = _pixel(tmp_path, out[0].path, 0.5, (120, 60))  # the banner's place at 180 px high: (100, 50)+
    assert r > 200 and b < 60  # early in the leg: red
    r, g, b = _pixel(tmp_path, out[0].path, 1.5, (120, 60))
    assert b > 200 and r < 60  # later: blue


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_a_later_piece_of_a_leg_carries_on_from_where_the_banner_was(tmp_path):
    first = _leg_with_banner(tmp_path, pieces=[{"file": "02_waypoint_01_leg.mp4"}, {"file": "02_waypoint_01_leg_cont2.mp4"}])
    second = tmp_path / "02_waypoint_01_leg_cont2.mp4"
    shutil.copy(first, second)  # 2 s too, so it starts 2 s into the leg: past the trace's last point, blue all along
    clips = [Clip(path=str(second), kind="route", duration=2.0)]

    out = page_compose.compose(clips, str(tmp_path), {"layout": side_by_side()})

    r, g, b = _pixel(tmp_path, out[0].path, 0.2, (120, 60))
    assert b > 200 and r < 60


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_a_banner_comes_in_and_a_leg_without_a_section_still_gets_it(tmp_path):
    leg = _leg_with_banner(tmp_path, anim="fade")
    clips = [Clip(path=str(leg), kind="route", duration=2.0)]
    only_pictures = {"sections": [s for s in side_by_side()["sections"] if s["kind"] == "pic"]}

    out = page_compose.compose(clips, str(tmp_path), {"layout": only_pictures})

    assert out[0].path != str(leg)  # composed only for its banner
    early = _pixel(tmp_path, out[0].path, 0.0, (120, 60))
    late = _pixel(tmp_path, out[0].path, 0.8, (120, 60))
    assert early[0] < 120 and late[0] > 200  # fading in from nothing, then whole


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_a_clean_leg_gets_no_banners_from_the_page_and_none_at_all_without_a_section(tmp_path):
    leg = _leg_with_banner(tmp_path)
    (tmp_path / "02_waypoint_01_leg.cards.json").write_text("{}", encoding="utf-8")  # the timeline carries the cards
    clips = [Clip(path=str(leg), kind="route", duration=2.0)]

    out = page_compose.compose(clips, str(tmp_path), {"layout": side_by_side()})
    assert out[0].path != str(leg)  # composed for its page layout
    assert _pixel(tmp_path, out[0].path, 0.5, (240, 60))[1] > 100  # the leg plays in its half
    r, g, b = _pixel(tmp_path, out[0].path, 0.5, (120, 60))  # where the banner would be: black
    assert r < 60 and g < 60 and b < 60

    only_pictures = {"sections": [s for s in side_by_side()["sections"] if s["kind"] == "pic"]}
    assert page_compose.compose(clips, str(tmp_path), {"layout": only_pictures})[0].path == str(leg)


def test_each_page_composes_with_its_own_sections(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(page_compose, "_key", lambda clips, sections, index, holds, banners=None: f"k{index}")
    monkeypatch.setattr(page_compose, "_compose_one",
                        lambda clips, sections, index, own, holds, out, banners=None: (seen.__setitem__(index, [s["id"] for s in sections]), out.write_bytes(b""))[1])
    legs = [s for s in side_by_side()["sections"] if s["kind"] == "leg_video"]
    pics = [dict(s, id="only_pic") for s in side_by_side()["sections"] if s["kind"] == "pic"]
    clips = [Clip(path=str(tmp_path / f"{k}.mp4"), kind=k, duration=1.0) for k in ("attraction", "route")]
    for clip in clips:
        Path(clip.path).write_bytes(b"")

    page_compose.compose(clips, str(tmp_path), {"layout": {"pages": {"leg": {"sections": legs}, "stop": {"sections": pics}}}})

    assert seen == {0: ["only_pic"], 1: ["leg"]}
    seen.clear()
    shutil.rmtree(tmp_path / "assets")  # the fake key would reuse the first run's files
    page_compose.compose(clips, str(tmp_path), {"layout": {"pages": {"stop": {"sections": pics}}}})
    assert seen == {0: ["only_pic"]}  # no leg page sections: the leg stays full frame


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_a_leg_with_no_attraction_clip_shows_its_stops_photo_in_the_picture_half(tmp_path):
    from PIL import Image

    leg = tmp_path / "02_waypoint_01_leg.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=320x180:r=10:d=1", "-pix_fmt", "yuv420p", str(leg)], check=True)
    (tmp_path / "02_waypoint_01_pieces.json").write_text(json.dumps({"leg": 1, "pieces": [{"file": leg.name, "target_waypoint_id": "w1"}]}), encoding="utf-8")
    Image.new("RGB", (64, 64), (255, 0, 0)).save(tmp_path / "stop.png")
    config = {"layout": side_by_side(), "waypoints": [{"id": "w0"}, {"id": "w1", "images": ["stop.png"]}]}

    out = page_compose.compose([Clip(path=str(leg), kind="route", duration=1.0)], str(tmp_path), config)

    frame = tmp_path / "f.png"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", out[0].path, "-frames:v", "1", str(frame)], check=True)
    r, g, b = Image.open(frame).convert("RGB").getpixel((40, 90))  # the left half
    assert r > 200 and b < 60  # the photo, not black


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_a_tall_leg_made_for_its_half_composes_into_a_16_9_page(tmp_path):
    from PIL import Image

    leg = tmp_path / "02_waypoint_01_leg.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=160x180:r=10:d=1", "-pix_fmt", "yuv420p", str(leg)], check=True)

    out = page_compose.compose([Clip(path=str(leg), kind="route", duration=1.0)], str(tmp_path), {"layout": side_by_side()})

    frame = tmp_path / "f.png"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", out[0].path, "-frames:v", "1", str(frame)], check=True)
    picture = Image.open(frame).convert("RGB")
    assert picture.size == (320, 180)
    r, g, b = picture.getpixel((240, 90))  # the right half is the leg, filling it
    assert b > 200 and r < 60


def test_the_compass_picture_follows_the_heading_at_each_moment_the_short_way_round(tmp_path):
    banner = {"states": {"0": "n.png", "90": "e.png", "355": "w5.png"}, "by": "heading"}
    trace = {"seconds": [0.0, 1.0, 2.0], "share": [0.0, 0.5, 1.0], "heading": [90, 5, 350]}

    listing = page_compose._banner_list(banner, trace, tmp_path, 0.0, 1.0, 3.0, tmp_path / "l.txt")

    names = [line.split("/")[-1].rstrip("'") for line in listing.read_text().splitlines() if line.startswith("file")]
    assert names[:3] == ["e.png", "n.png", "w5.png"]  # 5 degrees is nearer north than 355 is; 350 is nearer 355


def test_a_quote_in_the_banner_folder_is_escaped_for_ffmpeg(tmp_path):
    folder = tmp_path / "O'Brien"
    listing = page_compose._banner_list({"states": {"0": "a.png"}}, {}, folder, 0.0, 1.0, 2.0, tmp_path / "l.txt")

    entry = concat_entry(folder / "a.png")
    assert listing.read_text(encoding="utf-8") == f"{entry}duration 2.0000\n{entry}"


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
@pytest.mark.parametrize("shape, corner_cut", [({"kind": "ellipse"}, True),
    ({"kind": "polygon", "points": [[0, 0], [1, 1], [1, 0], [0, 1]]}, False),  # bow-tie: only has to render
    ({"kind": "polygon", "points": [[0, 0], [0.5, 0.5], [1, 1]]}, False)])  # flat: only has to render
def test_a_shaped_section_shows_black_outside_its_shape(tmp_path, shape, corner_cut):
    clip = tmp_path / "pic.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=320x180:r=10:d=1",
                    "-pix_fmt", "yuv420p", str(clip)], check=True)
    clips = [Clip(path=str(clip), kind="attraction", duration=1.0)]
    layout = side_by_side()
    plain = page_compose.compose(clips, str(tmp_path), {"layout": layout})[0].path
    layout["sections"][0]["shape"] = shape
    out = page_compose.compose(clips, str(tmp_path), {"layout": layout})[0].path
    assert out not in (str(clip), plain)
    if corner_cut:
        assert _pixel(tmp_path, out, 0, (3, 3))[0] < 40 and _pixel(tmp_path, out, 0, (80, 90))[0] > 200
