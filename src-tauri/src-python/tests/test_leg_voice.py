"""Where each narration piece's voice is, and how long a leg holds for it (leg_voice.VoiceClock)."""

import asyncio

from services.vdoprocessing.cliptiming import read_audio_offset
from services.vdoprocessing.pydeckrecorder.leg_voice import VoiceClock, _piece_lead

FPS = 24


def _clock(tmp_path, count=0, clip_start=0, cuts=0, cues=None):
    state = {"count": count, "clip_start": clip_start, "cuts": cuts, "last": b"frame"}
    written = []

    async def write(frame):
        written.append(frame)
        state["count"] += 1

    return VoiceClock(FPS, state, {"real_path": str(tmp_path / "piece.mp4")}, cues, write), state, written


def test_start_cues_are_one_per_piece_or_the_first_only():
    assert [_piece_lead([1.0, None, 3.0], n) for n in range(4)] == [1.0, 0.0, 3.0, 0.0]
    assert [_piece_lead(2.0, n) for n in range(2)] == [2.0, 0.0]


def test_a_card_stays_small_while_the_voice_is_still_talking(tmp_path):
    clock, state, _ = _clock(tmp_path)
    assert clock.card_hold(None, 5.0) is None  # no voice started: the usual beat
    assert clock.card_hold(2.0, 5.0) == 2.0
    clock.begin(0.0)
    state["count"] = FPS  # one second in, four left, less the card's pop
    assert abs(clock.card_hold(None, 5.0) - 3.7) < 1e-9
    assert abs(clock.card_hold(1.0, 5.0) - 3.7) < 1e-9
    state["count"] = 10 * FPS  # the voice is over
    assert clock.card_hold(None, 5.0) is None
    assert clock.card_hold(0.0, 5.0) == 0.0


def test_the_walk_waits_for_the_start_cue_or_delays_the_voice(tmp_path):
    path = str(tmp_path / "piece.mp4")
    clock, state, written = _clock(tmp_path, count=FPS)  # a 1 s opening, cue at 2 s: hold its last frame
    asyncio.run(clock.begin_walk(path, 2.0))
    assert (len(written), read_audio_offset(path), clock.start) == (FPS, 0.0, 0.0)

    clock, state, written = _clock(tmp_path, count=3 * FPS)  # a 3 s opening, cue at 1 s: the voice waits 2 s
    asyncio.run(clock.begin_walk(path, 1.0))
    assert (written, read_audio_offset(path), clock.start) == ([], 2.0, 2.0 * FPS)

    clock, state, written = _clock(tmp_path, count=3 * FPS)  # no cue: the voice starts with the walk
    asyncio.run(clock.begin_walk(path, None))
    assert (written, read_audio_offset(path)) == ([], 3.0)


def test_a_cut_piece_counts_from_its_own_clip(tmp_path):
    path = str(tmp_path / "piece.mp4")
    clock, state, written = _clock(tmp_path, count=120, clip_start=108, cuts=1, cues=[None, 1.0])
    asyncio.run(clock.open_piece())  # half a second of opening, its {start} at 1 s
    assert (len(written), read_audio_offset(path), clock.piece, clock.start) == (FPS // 2, 0.0, 1, 108)
