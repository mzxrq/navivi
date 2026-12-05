"""OverviewSettings: the renderer's typed view of the run's config, with today's defaults."""

from services import tuning
from services.vdoprocessing.overview_settings import OverviewSettings
from services.vdoprocessing.storyboard import for_config as storyboard_for


def test_an_empty_config_gives_the_defaults():
    s = OverviewSettings({})
    assert (s.cue_seconds, s.audio_seconds, s.recap_hold_seconds) == ({}, 0.0, float(tuning.OVERVIEW_RECAP_HOLD_SECONDS))
    assert (s.style, s.title, s.theme, s.hud, s.course_summary) == (tuning.DEFAULT_OVERVIEW_STYLE, None, None, None, None)
    assert s.course_trace_color == tuple(tuning.COURSE_TRACE_COLOR)
    assert (s.ending_highlight, s.cards_stay_switch, s.checkpoint_enabled) == (True, True, False)
    assert (s.duration, s.pause, s.summary_hold, s.summary_fade) == (30.0, 2.0, 4.0, 0.5)
    assert (s.intro_card_scale, s.intro_label_font_scale) == (1.3, 0.7)
    assert (s.sub_course, s.sub_course_points, s.cue_wait_tags, s.leg_route_path) == (None, [], set(), None)
    assert (s.leg_wide_intro, s.leg_intro_freeze, s.leg_summary_hold, s.leg_duration) == (False, 2.0, 2.0, 12.0)
    assert (s.leg_segment_summary, s.leg_map_border, s.leg_compass) == (True, True, True)
    assert s.timing("cue_wait_seconds") == float(storyboard_for({}).timings["cue_wait_seconds"])


def test_it_reads_the_config_as_it_is_now():
    # the pipeline fills cue times and totals into the same dict after the renderer is built
    config = {}
    s = OverviewSettings(config)
    config.update(overview_cue_seconds={"start": 2}, overview_audio_seconds="7.5", pause="3", overview_cards_stay=0,
                  sub_course_overview={"points": [1, 2]}, overview_cue_wait_tags=["end", 5], overview_cue_wait_seconds=9)
    assert (s.cue_seconds, s.audio_seconds, s.pause, s.cards_stay_switch) == ({"start": 2}, 7.5, 3.0, False)
    assert (s.sub_course_points, s.cue_wait_tags, s.timing("cue_wait_seconds")) == ([1, 2], {"end", "5"}, 9.0)
    s.cue_seconds["start"] = 99
    assert config["overview_cue_seconds"] == {"start": 2}  # a copy: the renderer may retime it
