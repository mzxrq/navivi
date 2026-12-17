from services.vdoprocessing.route2vdo import _leg_fingerprint_parts, leg_changed_parts
from services.vdoprocessing.videopipeline.render_look import look_options


def parts(landmark):
    return _leg_fingerprint_parts([], "dest", {"landmarks": [landmark]}, route_inputs="r")


def test_choosing_or_clearing_a_size_re_renders_the_leg():
    plain, big = parts({"label": "a"}), parts({"label": "a", "card_width": 360})
    assert "stopby_size" in leg_changed_parts(big, plain)
    assert "stopby_size" in leg_changed_parts(plain, big)
    assert leg_changed_parts(plain, plain) == []


def test_the_renderer_only_gets_the_key_when_the_project_sets_it():
    assert "stopby_photo_width" not in look_options({})
    assert look_options({"stopby_photo_width": 360})["stopby_photo_width"] == 360
