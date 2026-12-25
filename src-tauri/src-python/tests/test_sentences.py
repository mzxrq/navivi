"""Where each sentence of a finished voice is: exact when it was kept while joining, else found from the pauses."""

import asyncio
import json
import wave

import numpy as np
import pytest

from services import tuning
from services.tts import sentences
from services.vdoprocessing.videopipeline.audio_step import _speak
from services.vdoprocessing.videopipeline.timeline_step import Clip, _track, voice_sentences
from tests.voice_packages import IrodoriTTSClient

RATE = 8000
A, B, C = "加太の町を歩きます。", "石の階段を上ります。", "海が見えてきました。"


def _wav(path, *stretches):
    """Speech (a tone) and silence by turns, in seconds."""
    parts = [np.sin(np.arange(int(RATE * s)) * 0.5) * (8000 if i % 2 == 0 else 0) for i, s in enumerate(stretches)]
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setparams((1, 2, RATE, 0, "NONE", ""))
        w.writeframes(np.concatenate(parts).astype(np.int16).tobytes())
    return path


def _voice(tmp_path, text, *stretches):
    path = _wav(tmp_path / "assets" / "audio" / "02_waypoint_01_A.wav", *stretches)
    (path.parent / f"{path.name}.txt").write_text(text, encoding="utf-8")
    return path


def _told(path, words=""):
    return [(s["text"], s["start"], s["end"]) for s in sentences.read(path, words)]


def test_sentences_are_found_from_the_pauses(tmp_path):
    path = _voice(tmp_path, A + B + C, 2, 0.4, 2, 0.4, 2, 0.5)
    assert _told(path) == [(A, 0, 2.05), (B, 2.35, 4.45), (C, 4.75, 6.85)]


def test_exact_times_win_over_the_pauses(tmp_path):
    path = _voice(tmp_path, A + B, 1, 0.5, 1, 0.3, 2)  # a breath inside the first sentence
    sentences.write(path, [(A, 0, 2.5), (B, 2.8, 4.8)])
    assert _told(path) == [(A, 0, 2.5), (B, 2.8, 4.8)]


def test_two_sentences_recorded_together_are_divided_at_a_pause(tmp_path):
    path = _voice(tmp_path, A + B + C, 2, 0.4, 2, 0.4, 2)
    sentences.write(path, [(A + B, 0, 4.4), (C, 4.8, 6.8)])
    assert _told(path) == [(A, 0, 2.05), (B, 2.35, 4.4), (C, 4.8, 6.8)]


def test_a_long_sentence_recorded_in_two_pieces_is_one(tmp_path):
    path = _voice(tmp_path, "町を歩き、" + A + B, 1, 0.3, 2, 0.3, 2)
    sentences.write(path, [("町を歩き、", 0, 1), (A, 1.3, 3.3), (B, 3.6, 5.6)])
    assert _told(path) == [("町を歩き、" + A, 0, 3.3), (B, 3.6, 5.6)]


def test_a_note_of_another_recording_is_not_used(tmp_path):
    path = _voice(tmp_path, A + B, 2, 0.4, 2)
    sentences.write(path, [(A, 0, 1), (B, 1.2, 3)])
    _voice(tmp_path, A + B, 3, 0.4, 3)
    assert _told(path) == [(A, 0, 3.05), (B, 3.35, 6.4)]


def test_the_same_sentence_twice(tmp_path):
    assert _told(_voice(tmp_path, A + A, 2, 0.4, 2)) == [(A, 0, 2.05), (A, 2.35, 4.4)]


@pytest.mark.parametrize("text, stretches", [
    ("加太の町を歩きます", (2, 0.4, 2)),  # one sentence, no full stop
    (A + B, (4,)),  # no pause to cut at
    (A + B + C, (3, 0.4, 3)),  # two starts at one pause
    ("", (2, 0.4, 2)),
])
def test_what_cannot_be_told_apart_is_one_piece(tmp_path, text, stretches):
    assert sentences.read(_voice(tmp_path, text, *stretches)) == []


def test_a_voice_that_is_not_there_or_not_readable_has_none(tmp_path):
    assert sentences.read(tmp_path / "gone.wav") == []
    (tmp_path / "bad.wav").write_bytes(b"no")
    (tmp_path / "bad.wav.txt").write_text(A + B, encoding="utf-8")
    assert sentences.read(tmp_path / "bad.wav") == []


def test_abbreviations_and_numbers_do_not_end_a_sentence(tmp_path):
    told = _told(_voice(tmp_path, "Mt. Fuji is 3.5 km away. Now we go on walking.", 2, 0.4, 2))
    assert told == [("Mt. Fuji is 3.5 km away.", 0, 2.05), ("Now we go on walking.", 2.35, 4.4)]


def test_the_words_are_the_subtitles_unless_there_are_more_or_fewer(tmp_path):
    path = _voice(tmp_path, "カダを歩きます。" + B, 2, 0.4, 2)
    assert [t for t, *_ in _told(path, "加太を歩きます。" + B)] == ["加太を歩きます。", B]
    assert [t for t, *_ in _told(path, "加太を歩きます。")] == ["カダを歩きます。", B]


def test_it_says_which_recorded_pieces_a_sentence_is_in(tmp_path):
    path = _voice(tmp_path, A + B + C, 2, 0.4, 2, 0.4, 2)
    folder = tmp_path / ".navivi" / "voice_pieces" / path.stem
    folder.mkdir(parents=True)
    kept = [{"text": A + B, "takes": ["a.wav"]}, {"text": C[:3], "takes": ["b.wav"]}, {"text": C[3:], "takes": ["c.wav"]}]
    (folder / "pieces.json").write_text(json.dumps({"voice": None, "pieces": kept}), encoding="utf-8")
    assert [s["pieces"] for s in sentences.read(path)] == [[0], [0], [1, 2]]
    (folder / "pieces.json").write_text(json.dumps({"voice": None, "pieces": kept[:1]}), encoding="utf-8")
    assert all("pieces" not in s for s in sentences.read(path))


def test_a_new_voice_keeps_its_exact_starts(tmp_path, monkeypatch):
    monkeypatch.setattr(tuning, "TTS_MAX_CHUNK_CHARS", 12)
    monkeypatch.setattr(tuning, "TTS_MIN_CHUNK_CHARS", 0)
    monkeypatch.setattr(tuning, "TTS_CUTOFF_RATIO", 1e9)  # a tone does not fade out as a voice does
    client = IrodoriTTSClient(output_dir=tmp_path / "assets" / "audio")
    seconds = {A: (1, 0.6, 1, 0.3), B: (1.37, 0.3), C: (2, 0.3)}

    async def fake_call(text):
        return _wav(tmp_path / "take.wav", *seconds[text]).read_bytes()

    monkeypatch.setattr(client, "call_api", fake_call)
    path = asyncio.run(_speak(client, A + B + C, "02_waypoint_01_A.wav", tmp_path))
    told = sentences.read(path)
    assert [s["text"] for s in told] == [A, B, C]
    assert [round(s["end"] - s["start"], 2) for s in told] == [2.65, 1.42, 2.05]  # 0.05 s of silence is kept at the end
    with wave.open(str(path)) as w:
        heard = np.abs(np.frombuffer(w.readframes(w.getnframes()), np.int16)) > 500
    for s in told:
        at = int(s["start"] * RATE)
        first = np.flatnonzero(heard[max(0, at - 40):])[0] - min(at, 40)
        assert abs(first) <= 80  # within 0.01 s of where it is heard
    assert [s["pieces"] for s in told] == [[0], [1], [2]]


def test_the_timeline_tells_them(tmp_path):
    path = _voice(tmp_path, A + B, 2, 0.4, 2)
    track = _track(0, Clip(path="a.mp4", kind="route", duration=5, audio_path=str(path), subtitles=[{"start": 0, "end": 2, "text": A}, {"start": 2.4, "end": 4.4, "text": B}]))
    assert [(s["text"], s["start"]) for s in track["sentences"]] == [(A, 0), (B, 2.35)]
    assert "sentences" not in _track(0, Clip(path="a.mp4", kind="route", duration=5, audio_path=None))


def test_a_line_break_in_a_subtitle_does_not_end_a_sentence(tmp_path):
    path = _voice(tmp_path, "カダを歩きます。" + B, 2, 0.4, 2)
    srt = tmp_path / "a.srt"
    srt.write_text(f"1\n00:00:00,000 --> 00:00:02,000\n加太を\n歩きま…\n\n2\n00:00:02,400 --> 00:00:04,400\n{B}\n", encoding="utf-8")
    assert [s["text"] for s in voice_sentences(str(path), str(srt))] == ["カダを歩きます。", B]
    srt.write_text(srt.read_text(encoding="utf-8").replace("ま…", "ます。"), encoding="utf-8")
    assert [s["text"] for s in voice_sentences(str(path), str(srt))] == ["加太を歩きます。", B]


def test_the_subtitle_modes_tell_the_editor(tmp_path, monkeypatch):
    from services.cli import subtitle_commands

    path = _voice(tmp_path, "カダを歩きます。" + B, 2, 0.4, 2)
    (tmp_path / "job_config.json").write_text(json.dumps({"waypoints": [{"label": "A", "narration": "加太を歩きます。" + B}]}), encoding="utf-8")
    config = str(tmp_path / "job_config.json")
    reply = subtitle_commands.test_subtitle(config, waypoint_index=0)
    assert [s["text"] for s in reply["sentences"][path.name]] == ["加太を歩きます。", B]
    monkeypatch.setattr(subtitle_commands, "existing_audio_data", lambda _: {"audio_paths": [str(path)], "attraction_audio_paths": [None], "overview_audio_path": None})
    assert [s["start"] for s in subtitle_commands.test_subtitles(config)["sentences"][path.name]] == [0, 2.35]
