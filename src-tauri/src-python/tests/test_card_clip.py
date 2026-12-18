import json
import shutil
import subprocess

import pytest
from PIL import Image

from services.vdoprocessing import vdoexporter
from services.vdoprocessing.card_clip import card_clip

needs_ffmpeg = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")


def _pictures(tmp_path, keys):
    states = {}
    for i, k in enumerate(keys):
        Image.new("RGBA", (40, 20), (i * 2 % 256, 0, 0, 128)).save(tmp_path / f"s{k}.png")
        states[k] = str(tmp_path / f"s{k}.png")
    return states


def _probe(path, entry):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", entry, "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True)
    return out.stdout.strip()




@needs_ffmpeg
def test_a_card_with_100_states_is_one_clip_of_the_leg_length_with_alpha(tmp_path):
    states = _pictures(tmp_path, [str(k) for k in range(101)])
    trace = {"seconds": [i * 0.3 for i in range(100)], "share": [i / 99 for i in range(100)]}
    card = {"by": "share", "states": states, "clipStart": 0, "width": 40, "height": 20}
    clip = card_clip(card, trace, 30.0, tmp_path / "out")
    assert len(list((tmp_path / "out").glob("*.mov"))) == 1
    assert "a" in _probe(clip, "stream=pix_fmt")
    assert abs(float(_probe(clip, "stream=duration")) - 30.0) < 0.1
    assert card_clip(card, trace, 30.0, tmp_path / "out") == clip


@needs_ffmpeg
def test_five_cards_make_five_extra_inputs(tmp_path):
    states = _pictures(tmp_path, ["0"])
    (tmp_path / "leg.cards.json").write_text(json.dumps({"trace": {"seconds": [0.0], "share": [0], "heading": [0], "window": [[0, 1]]}}))
    card = {"by": "none", "states": states, "trace": str(tmp_path / "leg.cards.json"), "clipStart": 0}
    item = {"kind": "card", "card": card, "path": states["0"], "start": 0, "end": 2, "x": 0, "y": 0, "width": 40, "height": 20}
    found = vdoexporter.overlay_pictures([item] * 5)
    assert len(found) == 5 and all(f["picture"]["path"].endswith(".mov") and f["picture"]["trimIn"] == 0 for f in found)
    assert len({f["picture"]["path"] for f in found}) == 1
    graph = vdoexporter._overlay_graph(found, 1.0, "null")
    assert graph.count("overlay=") == 5 and "[5:v]" in graph and "[6:v]" not in graph


def test_state_choice_matches_the_editor(tmp_path):
    from services.vdoprocessing.card_clip import _state_at

    trace = {"seconds": [0, 1, 2, 3], "share": [0, 0.25, 0.5, 1], "heading": [0, 0, 0, 0], "window": [[0, 1], [0, 1], [1, 2], [2, 3]]}
    share = {"by": "share", "states": {"0": "a", "25": "b", "50": "c", "100": "d"}}
    assert [_state_at(share, trace, t) for t in (0, 0.9, 1, 2.5, 9)] == ["a", "a", "b", "c", "d"]
    window = {"by": "window", "states": {"0-1": "w1", "1-2": "w2", "2-3": "w3"}}
    assert [_state_at(window, trace, t) for t in (0.5, 1.99, 2, 3)] == ["w1", "w1", "w2", "w3"]


def test_half_a_percent_rounds_up_like_the_editor():
    from services.vdoprocessing.card_clip import _state_at

    trace = {"seconds": [0], "share": [0.015], "heading": [0], "window": [[0, 1]]}
    zero = {"by": "share", "states": {"0": "zero", "1": "one"}}
    assert _state_at(zero, {**trace, "share": [0.005]}, 0) == "one"  # round() would give 0


@needs_ffmpeg
def test_redrawn_pictures_under_the_same_names_make_a_new_clip(tmp_path):
    states = _pictures(tmp_path, ["0"])
    trace = {"seconds": [0.0], "share": [0], "heading": [0], "window": [[0, 1]]}
    card = {"by": "none", "states": states, "clipStart": 0, "width": 40, "height": 20}
    first = card_clip(card, trace, 1.0, tmp_path / "o")
    Image.new("RGBA", (80, 40), (0, 255, 0, 255)).save(states["0"])
    assert card_clip(card, trace, 1.0, tmp_path / "o") != first


def test_a_malformed_card_is_skipped_not_fatal(tmp_path):
    (tmp_path / "leg.cards.json").write_text(json.dumps({"trace": {"seconds": [], "share": [], "heading": [], "window": []}}))
    card = {"by": "share", "states": {"0": "x.png"}, "trace": str(tmp_path / "leg.cards.json"), "clipStart": 0}
    item = {"kind": "card", "card": card, "path": "x.png", "start": 0, "end": 2}
    assert vdoexporter.overlay_pictures([item]) == []


@needs_ffmpeg
def test_a_mid_trace_clip_start_and_a_window_change_land_at_the_right_time(tmp_path):
    states = {"0-1": str(tmp_path / "a.png"), "1-2": str(tmp_path / "b.png")}
    Image.new("RGBA", (40, 20), (255, 0, 0, 255)).save(tmp_path / "a.png")
    Image.new("RGBA", (40, 20), (0, 0, 255, 255)).save(tmp_path / "b.png")
    trace = {"seconds": [0, 5, 10], "share": [0] * 3, "heading": [0] * 3, "window": [[0, 1], [0, 1], [1, 2]]}
    card = {"by": "window", "states": states, "clipStart": 3.0}
    clip = card_clip(card, trace, 4.0, tmp_path / "o")  # trace 3..7: a until 5 (clip 2 s), then still a; no change inside
    assert _frame_color(clip, 0.1) == "red" and _frame_color(clip, 3.9) == "red"
    clip = card_clip({**card, "clipStart": 8.0}, trace, 4.0, tmp_path / "o")  # trace 8..12: a until 10, b after
    assert _frame_color(clip, 1.0) == "red" and _frame_color(clip, 3.0) == "blue"


def _frame_color(clip, at):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(at), "-i", str(clip), "-frames:v", "1", "-vf", "scale=1:1", "-pix_fmt", "rgba",
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return "red" if raw[0] > raw[2] else "blue"


def _card_track(duration, clip_start=0.0, trim_in=0.0):
    card = {"name": "next", "by": "none", "states": {"0": "a.png"}, "trace": "t.json", "x": 5, "y": 6, "width": 40, "height": 20, "anim": "fade"}
    return {"duration": duration, "clip_start": clip_start, "trim_in": trim_in, "cards": [card, {**card, "name": "leg_rail", "anim": "none"}]}


def test_a_pipeline_timeline_gets_one_card_overlay_per_card_at_the_clip_time():
    found = vdoexporter.track_card_overlays([{"duration": 4.0}, _card_track(10.0, clip_start=3.0, trim_in=1.0)])
    assert [(o["card"]["name"], o["start"], o["end"], o["card"]["clipStart"]) for o in found] == [("next", 4.0, 14.0, 4.0), ("leg_rail", 4.0, 14.0, 4.0)]
    assert found[0]["kind"] == "card" and found[0]["animIn"] == "fade" and "animIn" not in found[1]
    assert (found[0]["x"], found[0]["width"], found[0]["path"]) == (5, 40, "a.png")


def test_concat_adds_track_cards_only_when_the_editor_gave_none(monkeypatch):
    seen = []

    class Stop(Exception):
        pass

    monkeypatch.setattr(vdoexporter.VideoExporter, "_check_clips_exist", staticmethod(lambda tracks: None))
    monkeypatch.setattr(vdoexporter.VideoExporter, "_require_ffmpeg", staticmethod(lambda: "ffmpeg"))
    monkeypatch.setattr(vdoexporter.VideoExporter, "_timeline_size", staticmethod(lambda *a: (1920, 1080)))
    monkeypatch.setattr(vdoexporter.VideoExporter, "_remove_stale_temp_folders", staticmethod(lambda d: None))

    def grab(ffmpeg, tracks, tmp, size, fps, report, end):
        seen.append(None)
        raise Stop

    monkeypatch.setattr(vdoexporter.VideoExporter, "_mux_all_tracks", staticmethod(grab))
    import tempfile
    from pathlib import Path

    def run(timeline):
        captured = {}
        orig = vdoexporter.VideoExporter._burn_cues
        monkeypatch.setattr(vdoexporter.VideoExporter, "_burn_cues", staticmethod(lambda t: captured.update(t) or orig(t)))
        try:
            vdoexporter.VideoExporter.concat_from_timeline(timeline, str(Path(tempfile.mkdtemp()) / "o.mp4"))
        except Stop:
            pass
        return captured.get("overlays")

    pipeline = {"video_tracks": [_card_track(5.0)]}
    assert len(run(pipeline) or []) == 2
    editor = {"video_tracks": [{"duration": 5.0}], "overlays": [{"kind": "card", "card": {"name": "x"}, "start": 0, "end": 5}]}
    assert run(editor) == editor["overlays"]
    pipeline_shaped = {"video_tracks": [_card_track(5.0)], "overlays": [], "texts": [], "subtitles": [], "burn_subtitles": True}
    assert len(run(pipeline_shaped) or []) == 2  # the pipeline writes an (empty) overlays block too
    hidden = {"video_tracks": [{"duration": 5.0}], "overlays": []}  # an editor export, every card hidden: its tracks carry no cards
    assert run(hidden) == []
