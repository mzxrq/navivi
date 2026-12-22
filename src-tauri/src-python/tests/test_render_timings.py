"""What this PC's own renders teach the estimate: only pieces really made, each by its size."""

import asyncio
import json

import pytest

from services import render_timings as rt


@pytest.fixture
def clock(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(rt, "_clock", lambda: now[0])

    def tick(seconds):
        now[0] += seconds

    return tick


def saved(key):
    return rt.load()["pieces"].get(key, [])


def test_a_nested_piece_is_taken_off_its_parent(clock):
    with rt.piece("stage", "route:made") as stage:
        stage.units = 1
        clock(2)
        with rt.piece("leg", "1920x1080") as leg:
            clock(7)
            leg.units = 10
        clock(1)
    assert saved("leg|1920x1080") == [{"units": 10, "seconds": 7}]
    assert saved("stage|route:made") == [{"units": 1, "seconds": 3}]


def test_units_zero_records_nothing(clock):
    rt.begin_run()
    with rt.piece("clip", "cpu", "a"):
        clock(5)
    assert rt.load()["pieces"] == {} and rt.made() == set()


def test_a_reused_piece_records_nothing(clock):
    with rt.piece("outro") as outro:
        rt.reused()
        clock(0.1)
        outro.units = 12
    assert saved("outro|") == []


def test_an_exception_records_nothing_and_passes_on(clock):
    with rt.piece("stage") as stage:
        stage.units = 1
        with pytest.raises(RuntimeError), rt.piece("leg") as leg:
            leg.units = 4
            clock(3)
            raise RuntimeError("cancelled")
        clock(1)
    assert saved("leg|") == [] and saved("stage|") == [{"units": 1, "seconds": 1}]


def test_rate_is_total_over_total(clock):
    for units in (1, 9):
        with rt.piece("leg") as leg:
            leg.units = units
            clock(10)
    assert rt.rate("leg", "") == (2.0, 2)
    assert rt.rate("leg", "other") == (0.0, 0)


def test_a_broken_file_is_treated_as_empty(clock):
    rt.timings_path().write_text('{"pieces": [1', encoding="utf-8")
    assert rt.load() == {"pieces": {}, "pc": {}}
    rt.timings_path().write_text('{"pieces": {"leg|": "x"}}', encoding="utf-8")
    assert rt.rate("leg", "") == (0.0, 0)
    with rt.piece("leg") as leg:
        leg.units = 1
        clock(1)
    assert saved("leg|") == [{"units": 1, "seconds": 1}]


def test_keeps_the_last_twenty(clock):
    for units in range(1, 26):
        with rt.piece("leg") as leg:
            leg.units = units
            clock(1)
    assert [s["units"] for s in saved("leg|")] == list(range(6, 26))


def test_made_names_the_pieces_of_this_run(clock):
    rt.begin_run()
    with rt.naming("sub:"), rt.piece("leg", "", "1") as leg:
        leg.units = 1
        clock(1)
    assert rt.made() == {("leg", "sub:1")}
    rt.begin_run()
    assert rt.made() == set()


def test_a_folder_that_cannot_be_written_never_stops_a_render(clock, monkeypatch, tmp_path):
    (tmp_path / "file").write_text("", encoding="utf-8")
    monkeypatch.setenv("NAVIVI_TIMINGS_FILE", str(tmp_path / "file" / "t.json"))
    with rt.piece("leg") as leg:
        leg.units = 1
        clock(1)


def test_cached_lines_record_no_voice(tmp_path, clock):
    from services.tts.clients import ServerVoiceClient
    from services.tts.tts_config import TTSConfig
    from services.vdoprocessing.videopipeline import audio_step

    class Client(ServerVoiceClient):
        cached = True

        async def _speak_redoing(self, chunk):
            clock(3)
            self.posts += 0 if self.cached else 2  # one retake
            return [b""]

        def _polish_takes(self, takes):
            return takes

        def _remove_stray_bursts(self, path):
            pass

    client = Client(output_dir=tmp_path, config=TTSConfig(engine="kokoro"))
    asyncio.run(audio_step._speak(client, "こんにちは", "a.wav"))
    assert rt.load()["pieces"] == {}
    client.cached = False
    asyncio.run(audio_step._speak(client, "こんにちは", "a.wav"))
    (key, rows), = rt.load()["pieces"].items()
    assert key.startswith("voice|kokoro") and rows == [{"units": 5, "seconds": 3}]  # the retake adds time, not size


def test_the_stage_time_says_whether_anything_was_made(clock):
    recorder = rt.StageRecorder(("gps", "tts"))
    recorder.on_stage(1)
    clock(2)
    recorder.on_stage(2)
    with rt.piece("voice", "kokoro") as voice:
        voice.units = 5
        clock(4)
    clock(1)
    recorder.finish()
    assert json.loads(rt.timings_path().read_text(encoding="utf-8"))["pieces"] == {
        "stage|gps:idle": [{"units": 1, "seconds": 2}],
        "voice|kokoro": [{"units": 5, "seconds": 4}],
        "stage|tts:made": [{"units": 1, "seconds": 1}],
    }
