import json
import subprocess

import pytest
from PIL import Image

from services.vdoprocessing import vdoexporter
from services.vdoprocessing.vdoexporter import VideoExporter, logo_overlay
from services.vdoprocessing.videopipeline import render_from_timeline

FFMPEG = VideoExporter.resolve_ffmpeg()
needs_ffmpeg = pytest.mark.skipif(not FFMPEG, reason="ffmpeg not available")

CUES = [{"start": 0.1, "end": 0.9, "text": "hello"}]


def test_logo_overlay_positions():
    assert logo_overlay({"corner": "top-left", "size": 10}, 1920, 1080) == (192, "24:24")
    assert logo_overlay({"corner": "top-right", "size": 10}, 1920, 1080) == (192, "W-w-24:24")
    assert logo_overlay({"corner": "bottom-left", "size": 10}, 1920, 1080) == (192, "24:H-h-24")
    assert logo_overlay({"corner": "bottom-right", "size": 10}, 1920, 1080) == (192, "W-w-24:H-h-24")


def test_logo_overlay_bad_values_fall_back():
    assert logo_overlay({"corner": "middle", "size": 99}, 1000, 1080) == (250, "W-w-24:24")
    assert logo_overlay({"size": "x"}, 1000, 1080) == (80, "W-w-24:24")


def _clip(path, color_range="tv"):
    subprocess.run(
        [FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=black:s=320x240:r=25:d=1",
         "-pix_fmt", "yuv420p", "-color_range", color_range, str(path)],
        check=True,
    )
    return str(path)


@pytest.fixture
def project(tmp_path):
    folder = tmp_path / "ロゴ test"
    (folder / "assets" / "image").mkdir(parents=True)
    Image.new("RGBA", (40, 20), (255, 0, 0, 255)).save(folder / "assets" / "image" / "mark.png")
    return folder


def _logo(project):
    return {"file": str(project / "assets" / "image" / "mark.png"), "corner": "top-right", "size": 10}


def _timeline(clips, **extra):
    return {"video_tracks": [{"file_path": p, "duration": 1.0} for p in clips], "subtitles": CUES,
            "burn_subtitles": False, **extra}


def _has_logo(video, at, tmp_path):
    frame = tmp_path / "frame.png"
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-ss", str(at), "-i", str(video), "-frames:v", "1",
                    "-update", "1", str(frame)], check=True)
    r, g, b = Image.open(frame).convert("RGB").getpixel((320 - 5 - 16, 5 + 8))
    return r > 150 and g < 90 and b < 90


@needs_ffmpeg
def test_logo_is_on_first_and_last_frame_without_captions(project, tmp_path):
    clips = [_clip(tmp_path / "a.mp4"), _clip(tmp_path / "b.mp4")]
    plain, marked = tmp_path / "plain.mp4", tmp_path / "marked.mp4"
    VideoExporter.concat_from_timeline(_timeline(clips), str(plain))
    VideoExporter.concat_from_timeline(_timeline(clips, logo=_logo(project)), str(marked))
    assert _has_logo(marked, 0.1, tmp_path) and _has_logo(marked, 1.9, tmp_path)
    assert not _has_logo(plain, 0.1, tmp_path)
    from services.tts.ttsengine import FFmpegManager

    assert abs(FFmpegManager.get_media_duration(str(marked)) - FFmpegManager.get_media_duration(str(plain))) < 0.1


@needs_ffmpeg
def test_logo_with_captions(project, tmp_path):
    clips = [_clip(tmp_path / "a.mp4"), _clip(tmp_path / "b.mp4")]
    out = tmp_path / "out.mp4"
    VideoExporter.concat_from_timeline(_timeline(clips, logo=_logo(project), burn_subtitles=True), str(out))
    assert _has_logo(out, 0.1, tmp_path) and _has_logo(out, 1.9, tmp_path)


@needs_ffmpeg
def test_logo_survives_color_range_change(project, tmp_path):
    clips = [_clip(tmp_path / "a.mp4"), _clip(tmp_path / "b.mp4", "pc")]
    out = tmp_path / "out.mp4"
    VideoExporter.concat_from_timeline(_timeline(clips, logo=_logo(project)), str(out))
    assert _has_logo(out, 1.9, tmp_path)


@needs_ffmpeg
def test_missing_logo_file_warns_and_exports(project, tmp_path, capsys):
    out = tmp_path / "out.mp4"
    logo = {**_logo(project), "file": str(project / "gone.png")}
    VideoExporter.concat_from_timeline(_timeline([_clip(tmp_path / "a.mp4")], logo=logo), str(out))
    assert out.exists() and not _has_logo(out, 0.1, tmp_path)
    assert '"logo"' in capsys.readouterr().err


@needs_ffmpeg
def test_render_from_timeline_reads_project_logo(project, tmp_path):
    clip = _clip(project / "a.mp4")
    settings = {"logo": {"file": "assets/image/mark.png", "corner": "top-right", "size": 10}}
    (project / "job_config.json").write_text(json.dumps({"settings": settings}), encoding="utf-8")
    timeline = project / "timeline.json"
    out = tmp_path / "out.mp4"

    timeline.write_text(json.dumps(_timeline([clip])), encoding="utf-8")
    render_from_timeline(str(timeline), str(out))
    assert _has_logo(out, 0.1, tmp_path)

    timeline.write_text(json.dumps(_timeline([clip], logo=None)), encoding="utf-8")  # removed in the app
    render_from_timeline(str(timeline), str(out))
    assert not _has_logo(out, 0.1, tmp_path)


@needs_ffmpeg
def test_broken_logo_file_warns_and_keeps_the_captions(project, tmp_path, capsys):
    (project / "assets" / "image" / "mark.png").write_bytes(b"not a png")
    out = tmp_path / "out.mp4"
    VideoExporter.concat_from_timeline(
        _timeline([_clip(tmp_path / "a.mp4")], logo=_logo(project), burn_subtitles=True), str(out))
    err = capsys.readouterr().err
    assert out.exists() and '"logo"' in err and '"subtitles"' not in err


@needs_ffmpeg
def test_an_oversized_logo_warns_instead_of_failing_the_export(project, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)  # the 40x20 logo is now past twice the limit
    out = tmp_path / "out.mp4"
    VideoExporter.concat_from_timeline(_timeline([_clip(tmp_path / "a.mp4")], logo=_logo(project)), str(out))
    assert out.exists() and '"logo"' in capsys.readouterr().err


@needs_ffmpeg
def test_an_unusable_logo_does_not_reserve_progress_for_a_burn(project, tmp_path):
    logo = {**_logo(project), "file": str(project / "gone.png")}
    seen = []
    VideoExporter.concat_from_timeline(
        _timeline([_clip(tmp_path / "a.mp4")], logo=logo), str(tmp_path / "out.mp4"), on_progress=seen.append)
    assert max(p for p in seen if p < 100) >= 90


@needs_ffmpeg
def test_a_logo_ffmpeg_rejects_keeps_the_captions(project, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(vdoexporter, "_logo_chain", lambda *args: "nosuchfilter[v]")
    out = tmp_path / "out.mp4"
    burned = []
    real = VideoExporter.burn_subtitles
    monkeypatch.setattr(VideoExporter, "burn_subtitles",
                        lambda *a, **k: burned.append((a[1], k.get("logo"))) or real(*a, **k))
    VideoExporter.concat_from_timeline(
        _timeline([_clip(tmp_path / "a.mp4")], logo=_logo(project), burn_subtitles=True), str(out))
    err = capsys.readouterr().err
    assert out.exists() and '"logo"' in err and '"subtitles"' not in err
    assert burned[-1][0] and burned[-1][1] is None  # the captions went on again, without the logo


@needs_ffmpeg
def test_a_tall_logo_stays_on_the_frame(project, tmp_path):
    Image.new("RGBA", (10, 200), (255, 0, 0, 255)).save(project / "assets" / "image" / "mark.png")
    out = tmp_path / "out.mp4"
    VideoExporter.concat_from_timeline(
        _timeline([_clip(tmp_path / "a.mp4")], logo={**_logo(project), "size": 25}), str(out))
    frame = tmp_path / "tall.png"
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(out), "-frames:v", "1", "-update", "1",
                    str(frame)], check=True)
    image = Image.open(frame).convert("RGB")
    column = [y for y in range(240) if image.getpixel((320 - 5 - 4, y))[0] > 150]
    assert column and min(column) >= 4 and max(column) <= 235
