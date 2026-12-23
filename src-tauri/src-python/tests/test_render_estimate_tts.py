"""The first narration estimate on a CPU PC: close to what a real run costs, instead of ~10x too low."""

import pytest

from services import render_estimate as re_
from services import tuning


def seconds(requests, chars, quality="best", saved=True):
    return re_.cpu_narration_seconds(requests, chars, int(tuning.TTS_QUALITY_PRESETS[quality]["num_steps"]), saved)


def test_matches_the_measured_requests_to_within_a_fifth():
    measured = {  # (characters, preset) -> seconds, one request each, saved latent
        (6, "best"): 40.0, (14, "best"): 45.3, (31, "best"): 77.0,
        (6, "balanced"): 26.2, (14, "balanced"): 30.7, (31, "balanced"): 50.9,
        (6, "fast"): 19.5, (14, "fast"): 24.8, (31, "fast"): 42.0,
    }
    for (chars, preset), took in measured.items():
        assert seconds(1, chars, preset) == pytest.approx(took, rel=0.2)


def test_fewer_steps_and_a_saved_latent_are_cheaper():
    assert seconds(5, 100, "fast") < seconds(5, 100, "balanced") < seconds(5, 100, "best")
    assert seconds(5, 100, saved=True) < seconds(5, 100, saved=False)


def test_many_short_lines_cost_more_than_the_same_text_in_one_request():
    assert seconds(10, 100) > seconds(1, 100)


def test_nothing_to_say_costs_nothing():
    assert seconds(0, 0) == 0


def test_a_cpu_voice_costs_minutes_and_follows_its_quality():
    fast, best = (re_._voice_seconds(f"irodori:{q}", 100, gpu=False) for q in ("fast", "best"))
    assert 100 < fast * 1.5 and fast < best  # for 100 characters this is minutes, not the old ~20 s


def test_the_fast_voice_is_estimated_in_seconds_not_minutes():
    # 3 waypoints of narration on the Kokoro engine: ~12 lines, ~300 characters
    kokoro = re_.kokoro_narration_seconds(12, 300)
    assert 40 < kokoro < 120
    assert kokoro < re_.cpu_narration_seconds(12, 300, 40, True) / 5
    assert re_.kokoro_narration_seconds(0, 0) == 0


def test_the_engine_in_the_project_decides_which_estimate_is_used():
    kokoro, balanced, natural = (re_._voice_seconds(f"{e}:best", 300, gpu=False) for e in ("kokoro", "qwen3", "irodori"))
    assert kokoro < balanced < natural
    assert re_._voice_seconds("irodori:best", 300, gpu=True) < natural
    assert re_._voice_seconds("kokoro:best", 300, gpu=True) == kokoro  # it runs on the processor either way


def test_the_balanced_voice_sits_between_the_other_two():
    fast = re_.kokoro_narration_seconds(12, 300)
    balanced = re_.qwen3_narration_seconds(12, 300)
    natural = re_.cpu_narration_seconds(12, 300, 40, True)
    assert fast < balanced < natural
    assert re_.qwen3_narration_seconds(0, 0) == 0


def test_the_balanced_estimate_matches_what_was_measured():
    # 6, 14 and 31 characters took 10, 13 and 31 s once the model was loaded
    for chars, took in ((6, 10.4), (14, 13.0), (31, 31.4)):
        assert re_.qwen3_narration_seconds(1, chars) - 40 == pytest.approx(took, rel=0.3)
    # the 64-character, three-line narration took about 65 s at 1.25x speed (~9.5 s of audio)
    assert re_.qwen3_narration_seconds(3, 64) - 40 == pytest.approx(69, rel=0.2)
