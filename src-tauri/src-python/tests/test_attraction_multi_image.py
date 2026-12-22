"""A waypoint with several photos: the clips are combined automatically
(no approval step) and the result lasts as long as the narration."""

import json
import subprocess

import pytest
from PIL import Image

from services.config.job_config import JobConfigManager
from services.tts.ttsengine import FFmpegManager
from services.vdoprocessing.img2vdo import AttractionVideoGenerator


def _fake_clip(path, seconds):
    subprocess.run(
        [FFmpegManager.resolve_ffmpeg_bin(), "-y", "-loglevel", "error", "-f", "lavfi",
         "-i", f"testsrc2=size=1280x704:rate=24:duration={seconds}", "-pix_fmt", "yuv420p", str(path)],
        check=True,
    )
    return str(path)


@pytest.fixture
def generator(tmp_path, monkeypatch):
    cfg = tmp_path / "job_config.json"
    cfg.write_text(json.dumps({"directory_path": str(tmp_path), "waypoints": [], "settings": {"upscale_popup_images": False}}), encoding="utf-8")
    gen = AttractionVideoGenerator(JobConfigManager(str(cfg)))

    # Wan stand-in: every moving photo gives a 2 s clip; "none" stays the real still clip.
    real = AttractionVideoGenerator._generate_single_clip

    def fake(self, image, prompt, duration_sec=6.0, save_path=None, place=None, ai=None):
        if str(prompt).lower() == "none":
            return real(self, image, prompt, duration_sec, save_path, place)
        return _fake_clip(save_path, 2.0)

    monkeypatch.setattr(AttractionVideoGenerator, "_generate_single_clip", fake)
    return gen


def _photos(tmp_path, n):
    paths = []
    for i in range(n):
        p = tmp_path / f"p{i}.jpg"
        Image.new("RGB", (900, 600), (40 * i, 90, 120)).save(p)
        paths.append(str(p))
    return paths


def test_three_photos_are_combined_to_the_narration_length(generator, tmp_path):
    out = generator.process_attraction_video(
        popup_image_entry=_photos(tmp_path, 3),
        prompt_text=["pan-down", "none", "pan-right"],
        target_audio_duration=12.0,
        output_filename="04_attraction_05_test.mp4",
        force=True,
    )
    assert out and FFmpegManager.get_media_duration(out) == pytest.approx(12.0, abs=0.3)
    # Nothing left parked for an approval step, and no temp pieces left over;
    # each photo's raw clip is kept for reuse.
    leftovers = {p.name for p in generator.output_dir.iterdir() if p.is_file() and p.suffix != ".signlock"}
    assert "04_attraction_05_test.mp4" in leftovers
    others = leftovers - {"04_attraction_05_test.mp4"}
    assert len(others) == 3 and all(n.startswith("raw_04_attraction_05_test_") for n in others)


def test_single_moving_photo_keeps_moving_to_the_narration_end(generator, tmp_path):
    out = generator.process_attraction_video(
        popup_image_entry=_photos(tmp_path, 1),
        prompt_text=["pan-down"],
        target_audio_duration=15.0,
        output_filename="04_attraction_06_single.mp4",
        force=True,
    )
    # Not cut back to the raw-clip cap: the slow move carries it to 15 s.
    assert out and FFmpegManager.get_media_duration(out) == pytest.approx(15.0, abs=0.3)


def test_changed_camera_preset_regenerates_the_clip(generator, tmp_path, monkeypatch):
    photos = _photos(tmp_path, 1)
    kwargs = dict(popup_image_entry=photos, target_audio_duration=4.0,
                  output_filename="04_attraction_08_pan.mp4")
    generator.process_attraction_video(prompt_text=["pan-down"], **kwargs)

    calls = []
    real = AttractionVideoGenerator._generate_single_clip
    monkeypatch.setattr(
        AttractionVideoGenerator, "_generate_single_clip",
        lambda self, *a, **k: calls.append(a[1]) or real(self, *a, **k),
    )
    generator.process_attraction_video(prompt_text=["Pan Down"], **kwargs)
    assert calls == []  # same preset, other spelling: reused
    generator.process_attraction_video(prompt_text=["pan-left"], **kwargs)
    assert calls == ["pan-left"]


@pytest.fixture
def calls(monkeypatch):
    seen = []
    real = AttractionVideoGenerator._generate_single_clip
    monkeypatch.setattr(
        AttractionVideoGenerator, "_generate_single_clip",
        lambda self, *a, **k: seen.append((a[0], a[1], a[2])) or real(self, *a, **k),
    )
    return seen


def _raws(generator, stem):
    return sorted(p.name for p in generator.output_dir.glob(f"raw_{stem}_*.mp4"))


def test_added_photo_only_generates_the_new_one(generator, tmp_path, calls):
    photos = _photos(tmp_path, 2)
    kwargs = dict(target_audio_duration=10.0, output_filename="04_attraction_09_add.mp4")
    generator.process_attraction_video(popup_image_entry=photos[:1], prompt_text=["pan-down"], **kwargs)
    calls.clear()

    out = generator.process_attraction_video(
        popup_image_entry=photos, prompt_text=["pan-down", "pan-left"], **kwargs
    )
    assert [(img, pan) for img, pan, _ in calls] == [(photos[1], "pan-left")]
    assert calls[0][2] == pytest.approx(5.0)
    assert out and FFmpegManager.get_media_duration(out) == pytest.approx(10.0, abs=0.3)
    assert len(_raws(generator, "04_attraction_09_add")) == 2


def test_changed_preset_regenerates_only_that_photo(generator, tmp_path, calls):
    photos = _photos(tmp_path, 2)
    kwargs = dict(popup_image_entry=photos, target_audio_duration=8.0,
                  output_filename="04_attraction_10_change.mp4")
    generator.process_attraction_video(prompt_text=["pan-down", "pan-left"], **kwargs)
    before = _raws(generator, "04_attraction_10_change")
    calls.clear()

    generator.process_attraction_video(prompt_text=["pan-up", "pan-left"], **kwargs)
    assert [(img, pan) for img, pan, _ in calls] == [(photos[0], "pan-up")]
    after = _raws(generator, "04_attraction_10_change")
    assert len(after) == 2 and len(set(before) & set(after)) == 1  # old photo-1 clip removed


@pytest.mark.slow
def test_removed_photo_regenerates_a_clip_made_for_a_shorter_share(generator, tmp_path, calls, monkeypatch):
    from services import tuning

    monkeypatch.setattr(tuning, "ATTRACTION_REGENERATE_FOR_LONGER_NARRATION", True)
    photos = _photos(tmp_path, 2)
    kwargs = dict(target_audio_duration=8.0, output_filename="04_attraction_11_remove.mp4")
    generator.process_attraction_video(
        popup_image_entry=photos, prompt_text=["pan-down", "pan-left"], **kwargs
    )
    calls.clear()

    generator.process_attraction_video(popup_image_entry=photos[:1], prompt_text=["pan-down"], **kwargs)
    assert [(img, pan, d) for img, pan, d in calls] == [(photos[0], "pan-down", pytest.approx(8.0))]
    assert len(_raws(generator, "04_attraction_11_remove")) == 1


@pytest.fixture
def shares(monkeypatch):
    seen = []
    real = AttractionVideoGenerator._fit_clip_to_share
    monkeypatch.setattr(
        AttractionVideoGenerator, "_fit_clip_to_share",
        lambda self, clip, share, *a, **k: seen.append(round(share, 2)) or real(self, clip, share, *a, **k),
    )
    return seen


def test_a_changed_script_refits_the_kept_clips_without_generating(generator, tmp_path, calls, shares):
    photos = _photos(tmp_path, 2)
    kwargs = dict(popup_image_entry=photos, prompt_text=["pan-down", "none"],
                  output_filename="04_attraction_15_script.mp4")
    generator.process_attraction_video(target_audio_duration=8.0, **kwargs)
    calls.clear()
    shares.clear()

    for seconds in (12.0, 5.0):  # longer, then shorter narration
        out = generator.process_attraction_video(target_audio_duration=seconds, **kwargs)
        assert calls == []  # no photo generated again
        assert shares[-2:] == [seconds / 2, seconds / 2]  # each photo trimmed or extended equally
        assert FFmpegManager.get_media_duration(out) == pytest.approx(seconds, abs=0.3)

    shares.clear()
    generator.process_attraction_video(target_audio_duration=5.0, **kwargs)
    assert shares == []  # same narration: the finished clip is reused as is


def test_without_kept_clips_the_finished_clip_itself_is_refitted(generator, tmp_path, calls):
    photos = _photos(tmp_path, 1)
    kwargs = dict(popup_image_entry=photos, prompt_text=["pan-down"], output_filename="04_attraction_16_bare.mp4")
    generator.process_attraction_video(target_audio_duration=6.0, **kwargs)
    for raw in generator.output_dir.glob("raw_04_attraction_16_bare_*.mp4"):
        raw.unlink()
    calls.clear()

    out = generator.process_attraction_video(target_audio_duration=4.0, **kwargs)
    assert calls == []
    assert FFmpegManager.get_media_duration(out) == pytest.approx(4.0, abs=0.3)
    assert generator._read_inputs("04_attraction_16_bare.mp4")["target"] == 4.0


def test_index_named_clip_from_an_older_run_is_reused(generator, tmp_path, calls):
    photos = _photos(tmp_path, 1)
    stem = "04_attraction_12_legacy"
    _fake_clip(generator.output_dir / f"raw_{stem}_00.mp4", 4.0)
    inputs = generator._inputs_path(f"{stem}.mp4")
    inputs.parent.mkdir(parents=True, exist_ok=True)
    inputs.write_text(json.dumps({"pans": ["panright"]}), encoding="utf-8")

    out = generator.process_attraction_video(
        popup_image_entry=photos, prompt_text=["pan-right"], target_audio_duration=4.0,
        output_filename=f"{stem}.mp4",
    )
    assert out and calls == []
    assert len(_raws(generator, stem)) == 1 and not (generator.output_dir / f"raw_{stem}_00.mp4").exists()


@pytest.fixture
def slow_moves(monkeypatch):
    from services.vdoprocessing import slow_move

    seen = []
    real = slow_move.extend_with_slow_move
    monkeypatch.setattr(
        slow_move, "extend_with_slow_move",
        lambda path, target, *a, **k: seen.append(target) or real(path, target, *a, **k),
    )
    return seen


def test_capped_wan_clip_is_finished_with_the_slow_zoom_out(generator, tmp_path, slow_moves):
    out = generator.process_attraction_video(
        popup_image_entry=_photos(tmp_path, 1), prompt_text=["pan-down"],
        target_audio_duration=15.0, output_filename="04_attraction_13_cap.mp4",
    )
    assert slow_moves == [15.0]
    assert out and FFmpegManager.get_media_duration(out) == pytest.approx(15.0, abs=0.3)


def test_small_gap_is_held_not_zoomed(generator, tmp_path, slow_moves, monkeypatch):
    monkeypatch.setattr("services.tuning.ATTRACTION_SLOW_MOVE_STYLE", "zoomout")
    out = generator.process_attraction_video(
        popup_image_entry=_photos(tmp_path, 1), prompt_text=["pan-down"],
        target_audio_duration=2.6, output_filename="04_attraction_14_gap.mp4",
    )
    assert slow_moves == []
    assert out and FFmpegManager.get_media_duration(out) == pytest.approx(2.6, abs=0.3)


def test_still_photo_is_held_for_the_whole_narration(generator, tmp_path):
    out = generator.process_attraction_video(
        popup_image_entry=_photos(tmp_path, 1),
        prompt_text=["none"],
        target_audio_duration=14.0,
        output_filename="04_attraction_07_still.mp4",
        force=True,
    )
    assert out and FFmpegManager.get_media_duration(out) == pytest.approx(14.0, abs=0.3)


def _fake_video(path, seconds, sound=False):
    """Footage as the user would add it: a clip with (or without) its own sound."""
    cmd = [FFmpegManager.resolve_ffmpeg_bin(), "-y", "-loglevel", "error", "-f", "lavfi",
           "-i", f"testsrc2=size=1280x704:rate=24:duration={seconds}"]
    if sound:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}", "-c:a", "aac"]
    subprocess.run([*cmd, "-pix_fmt", "yuv420p", str(path)], check=True)
    return str(path)


def test_own_footage_replaces_the_first_photo_and_plays_before_the_rest(generator, tmp_path, calls):
    photos = _photos(tmp_path, 2)
    out = generator.process_attraction_video(
        popup_image_entry=photos, prompt_text=["pan-down", "pan-left"],
        target_audio_duration=10.0, output_filename="04_attraction_17_mix.mp4",
        videos=[_fake_video(tmp_path / "own.mp4", 3.0)],
    )
    # Photo 1 is replaced by the footage (3 s), so only photo 2 is generated - for the 7 s the footage leaves.
    assert [(img, pan) for img, pan, _ in calls] == [(photos[1], "pan-left")]
    assert calls[0][2] == pytest.approx(7.0, abs=0.2)
    assert len(_raws(generator, "04_attraction_17_mix")) == 2
    assert out and FFmpegManager.get_media_duration(out) == pytest.approx(10.0, abs=0.3)


def test_footage_for_half_the_narration_leaves_the_other_half_to_generate(generator, tmp_path, calls):
    photos = _photos(tmp_path, 1)
    out = generator.process_attraction_video(
        popup_image_entry=photos, prompt_text=["pan-down"],
        target_audio_duration=12.0, output_filename="04_attraction_20_half.mp4",
        videos=[_fake_video(tmp_path / "half.mp4", 6.0)],
    )
    # Even the photo the footage would have replaced is used, for exactly the time that is left.
    assert [(img, pan) for img, pan, _ in calls] == [(photos[0], "pan-down")]
    assert calls[0][2] == pytest.approx(6.0, abs=0.2)
    assert out and FFmpegManager.get_media_duration(out) == pytest.approx(12.0, abs=0.3)


def test_footage_as_long_as_the_narration_leaves_nothing_to_generate(generator, tmp_path, calls):
    out = generator.process_attraction_video(
        popup_image_entry=_photos(tmp_path, 2), prompt_text=["pan-down", "pan-left"],
        target_audio_duration=6.0, output_filename="04_attraction_21_long.mp4",
        videos=[_fake_video(tmp_path / "long.mp4", 8.0)],
    )
    assert calls == []
    assert out and FFmpegManager.get_media_duration(out) == pytest.approx(6.0, abs=0.3)


def test_two_videos_keep_their_lengths_and_the_photo_gets_the_rest(generator, tmp_path, calls):
    photos = _photos(tmp_path, 3)
    generator.process_attraction_video(
        popup_image_entry=photos, prompt_text=["pan-down", "pan-left", "pan-right"],
        target_audio_duration=15.0, output_filename="04_attraction_22_two.mp4",
        videos=[_fake_video(tmp_path / "one.mp4", 3.0), _fake_video(tmp_path / "two.mp4", 5.0)],
    )
    assert [(img, pan) for img, pan, _ in calls] == [(photos[2], "pan-right")]
    assert calls[0][2] == pytest.approx(7.0, abs=0.2)


def test_a_clip_made_with_the_old_even_split_is_refitted(generator, tmp_path):
    import os

    kwargs = dict(
        popup_image_entry=_photos(tmp_path, 2), prompt_text=["pan-down", "pan-left"],
        target_audio_duration=10.0, output_filename="04_attraction_23_old.mp4",
        videos=[_fake_video(tmp_path / "old.mp4", 3.0)],
    )
    out = generator.process_attraction_video(**kwargs)
    first = os.stat(out).st_mtime_ns
    generator.process_attraction_video(**kwargs)
    assert os.stat(out).st_mtime_ns == first
    record = generator._inputs_path("04_attraction_23_old.mp4")
    saved = json.loads(record.read_text(encoding="utf-8"))
    saved.pop("cuts", None)  # as a clip from before this rule was recorded
    record.write_text(json.dumps(saved), encoding="utf-8")
    generator.process_attraction_video(**kwargs)
    assert os.stat(out).st_mtime_ns != first


def test_kept_sound_follows_the_footage_into_the_mixed_clip(generator, tmp_path):
    from services.vdoprocessing.user_videos import original_sound_path

    out = generator.process_attraction_video(
        popup_image_entry=_photos(tmp_path, 2), prompt_text=["pan-down", "pan-left"],
        target_audio_duration=8.0, output_filename="04_attraction_18_sound.mp4",
        videos=[_fake_video(tmp_path / "loud.mp4", 3.0, sound=True)], video_sound=[True],
    )
    sidecar = original_sound_path(out)
    assert sidecar.exists()
    assert FFmpegManager.get_media_duration(str(sidecar)) == pytest.approx(8.0, abs=0.3)


def test_no_kept_sound_leaves_no_sidecar(generator, tmp_path):
    from services.vdoprocessing.user_videos import original_sound_path

    out = generator.process_attraction_video(
        popup_image_entry=_photos(tmp_path, 1), prompt_text=["pan-down"],
        target_audio_duration=6.0, output_filename="04_attraction_19_quiet.mp4",
        videos=[_fake_video(tmp_path / "quiet.mp4", 3.0, sound=True)],
    )
    assert out and not original_sound_path(out).exists()


def test_clip_is_remade_when_its_photos_change(generator, tmp_path, monkeypatch):
    first, second = _photos(tmp_path, 2)
    kwargs = dict(prompt_text=["pan-down"], target_audio_duration=0, output_filename="04_attraction_07_swap.mp4")
    out = generator.process_attraction_video(popup_image_entry=[first], **kwargs)

    calls = []
    real = AttractionVideoGenerator._generate_single_clip
    monkeypatch.setattr(
        AttractionVideoGenerator, "_generate_single_clip",
        lambda self, *a, **k: calls.append(a[0]) or real(self, *a, **k),
    )
    assert generator.process_attraction_video(popup_image_entry=[first], **kwargs) == out
    assert calls == []
    generator.process_attraction_video(popup_image_entry=[second], **kwargs)
    assert calls == [second]


@pytest.fixture
def timed(monkeypatch):
    """(variant, units) of every clip recorded as this PC's speed."""
    from services import render_timings

    found = []
    monkeypatch.setattr(render_timings, "_record", lambda piece, _seconds: found.append((piece.variant, round(piece.units))))
    monkeypatch.setattr(AttractionVideoGenerator, "new_clip_kind", lambda self, prompts, ai=None: "+".join(prompts))
    return found


def test_only_the_photos_really_made_count_as_speed(generator, tmp_path, timed):
    photos = _photos(tmp_path, 3)
    generator.process_attraction_video(photos[:2], ["zoom-in", "zoom-out"], 6.0, output_filename="a.mp4")
    generator.process_attraction_video(photos, ["zoom-in", "zoom-out", "none"], 6.0, output_filename="a.mp4")
    assert timed == [("zoom-in+zoom-out", 6), ("none", 2)]


def test_a_cancelled_clip_finished_from_its_kept_photos_is_not_the_effects_speed(generator, tmp_path, timed):
    photos = _photos(tmp_path, 2)
    generator.process_attraction_video(photos, ["zoom-in", "zoom-out"], 6.0, output_filename="a.mp4")
    (generator.output_dir / "a.mp4").unlink()  # cancelled after the photos, before they were joined
    generator.process_attraction_video(photos, ["zoom-in", "zoom-out"], 6.0, output_filename="a.mp4")
    assert timed == [("zoom-in+zoom-out", 6), ("refit", 6)]


def test_photos_made_again_for_a_longer_voice_are_not_a_refit(generator, tmp_path, timed, monkeypatch):
    from services import tuning

    monkeypatch.setattr(tuning, "ATTRACTION_REGENERATE_FOR_LONGER_NARRATION", True)
    photos = _photos(tmp_path, 2)
    for seconds in (6.0, 12.0):
        generator.process_attraction_video(photos, ["zoom-in", "zoom-out"], seconds, output_filename="a.mp4")
    assert timed == [("zoom-in+zoom-out", 6), ("zoom-in+zoom-out", 12)]
