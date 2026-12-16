from services.localization.overview_script import course_summary
from services.localization.route_brief import build_brief
from services.vdoprocessing.videopipeline.render_step import _summary_for_render

WPS = [{"lat": 34.0, "lng": 135.0, "label": "a"}, {"lat": 34.02, "lng": 135.0, "label": "b"}]


def test_total_time_minutes_reaches_the_outro_and_the_ending_card():
    brief = build_brief({"waypoints": WPS, "settings": {"total_time_minutes": 135}})
    assert brief["total_minutes"] == 135
    assert round(course_summary(brief)["total_duration_seconds"]) == 135 * 60


def test_no_override_keeps_the_computed_time():
    brief = build_brief({"waypoints": WPS})
    assert brief["total_minutes"] == sum(leg["minutes"] for leg in brief["legs"]) != 135


def test_total_time_minutes_reaches_the_map_card():
    out = _summary_for_render({}, {}, {"walking": 3000.0, "ferry": 1000.0}, [], 135)
    assert round(out["total_duration_seconds"]) == 135 * 60
    assert round(out["mode_duration"]["ferry"]) == 135 * 15
    assert _summary_for_render({}, {}, {"walking": 3000.0}, [], None)["total_duration_seconds"] == 3000.0
