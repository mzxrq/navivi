"""The project's scene list (docs/ADDON_PLAN.md Phase 3.3): the default is today's video."""

import pytest

from services.vdoprocessing.videopipeline.scene_list import SceneListError, default_scenes, scenes_of, used


def _uses(scenes):
    return [e["use"] for e in scenes]


def test_the_default_list_is_todays_video_in_todays_order():
    assert _uses(default_scenes({}, False)) == [
        "navivi.intro", "navivi.overview", "navivi.legs", "navivi.finale", "navivi.outro"]
    assert _uses(default_scenes({}, True))[-1] == "navivi.sub-course"


@pytest.mark.parametrize("settings, gone", [
    ({"enable_intro": False}, {"navivi.intro"}),
    ({"enable_outro": False}, {"navivi.outro", "navivi.finale"}),  # a finale only leads into an outro
    ({"enable_finale": False}, {"navivi.finale"}),
])
def test_the_settings_that_switch_a_scene_off_leave_it_out_of_the_default(settings, gone):
    assert used(default_scenes({}, False)) - used(default_scenes(settings, False)) == gone


def test_a_project_without_scenes_gets_the_default():
    assert scenes_of({"settings": {"enable_intro": False}}) == default_scenes({"enable_intro": False}, False)


def test_a_project_can_leave_out_the_intro_the_outro_the_finale_and_the_sub_course():
    listed = [{"use": "navivi.overview"}, {"use": "navivi.legs"}]
    assert scenes_of({"scenes": listed}, True) == listed


@pytest.mark.parametrize("scenes, message", [
    ("nope", "a list"),
    ([{"use": "navivi.overview"}, {"use": "navivi.legs"}, {"use": "someone.else"}], r"scenes\[3\].*someone.else"),
    ([{"use": "navivi.legs"}, {"use": "navivi.legs"}], "listed twice"),
    ([], "keep at least one part"),
    ([{"use": "navivi.finale"}], "cannot be the only part"),
    ([{"use": "navivi.intro"}, {"use": "navivi.legs"}, {"use": "navivi.overview"}], "right before navivi.overview"),
    ([{"use": "navivi.sub-course"}, {"use": "navivi.overview"}, {"use": "navivi.legs"}], "has to be last"),
    ([{}, {"use": "navivi.legs"}], r"scenes\[1\]"),
])
def test_a_list_that_cannot_run_is_refused_with_the_entry_named(scenes, message):
    with pytest.raises(SceneListError, match=message):
        scenes_of({"scenes": scenes})


def test_the_other_scenes_may_be_put_in_any_order():
    listed = [{"use": "navivi.outro"}, {"use": "navivi.legs"}, {"use": "navivi.overview"}, {"use": "navivi.finale"}]
    assert scenes_of({"scenes": listed}) == listed


@pytest.mark.parametrize("uses", [["navivi.overview"], ["navivi.legs"], ["navivi.intro", "navivi.legs"], ["navivi.outro"]])
def test_no_part_is_mandatory(uses):
    listed = [{"use": use} for use in uses]
    assert scenes_of({"scenes": listed}) == listed


def test_without_the_overview_its_voice_and_captions_go_nowhere():
    from types import SimpleNamespace

    from services.vdoprocessing.videopipeline import pipeline

    subtitles = SimpleNamespace(legs=[], attractions=[], overview="o.srt", intro="i.srt")
    voice = {"intro_path": "intro.mp4", "intro_voice": None, "voice_start": 1.0, "overview_lead": 0.0}
    for scenes, expected in ((("navivi.overview",), ("o.wav", "o.srt", 1.0)), (("navivi.intro", "navivi.legs"), (None, None, None))):
        run = SimpleNamespace(settings={}, scenes=scenes)
        got = pipeline._narration(run, {"overview_audio_path": "o.wav"}, subtitles, voice, [], [])
        assert (got["overview_audio_path"], got["overview_subtitle_path"], got["overview_voice_start"]) == expected
