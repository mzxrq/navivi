"""PinPainter: which color and label a pin gets, from the project's settings."""
from services import tuning
from services.vdoprocessing.spatial_renderer.pins import PinPainter


def _wp(index, **data):
    return {"index": index, "data": data, "order": index}


def test_a_pin_painter_uses_the_default_colors():
    pins = PinPainter(graphics=None)
    assert pins.label_and_color(_wp(0), 5) == ("S", tuning.START_PIN_COLOR, None)
    assert pins.label_and_color(_wp(4), 5) == ("E", tuning.END_PIN_COLOR, None)


def test_a_project_color_replaces_only_its_own_default():
    pins = PinPainter(None, {"start_pin_color": [1, 2, 3]})
    assert pins.start_color == (1, 2, 3)
    assert pins.end_color == tuning.END_PIN_COLOR


def test_a_loop_route_splits_the_end_pin_and_is_asked_only_when_needed():
    asked = []
    pins = PinPainter(None, is_loop_route=lambda: asked.append(1) or True)
    assert not asked
    assert pins.label_and_color(_wp(4), 5) == ("E", tuning.START_PIN_COLOR, tuning.END_PIN_COLOR)
    assert asked
