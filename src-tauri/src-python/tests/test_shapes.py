import pytest

from services import shapes
from services.hudtheme import layout
from services.page_layout import side_by_side, validate_layout

SQUARE = {"kind": "polygon", "points": [[0, 0], [1, 0], [1, 1], [0, 1]]}


def test_outline_of_a_rounded_square_and_a_circle():
    points = shapes.outline({**SQUARE, "round": 0.2}, 100, 100)
    assert len(points) == 36
    assert points[0] == pytest.approx((0, 20)) and points[4] == pytest.approx((5, 5)) and points[8] == pytest.approx((20, 0))
    oval = shapes.outline({"kind": "ellipse"}, 200, 100)
    assert len(oval) == 64 and oval[0] == pytest.approx((100, 0)) and oval[16] == pytest.approx((200, 50))


@pytest.mark.parametrize("bad", ["circle", {"kind": "star"}, {"kind": "polygon", "points": [[0, 0], [1, 1]]},
                                 {"kind": "polygon", "points": [[0, 0]] * 9},
                                 {**SQUARE, "points": [[0, 0], [1, 0], [2, 1]]}, {**SQUARE, "round": 0.6},
                                 {**SQUARE, "round": True}, {**SQUARE, "round": -0.1},
                                 {**SQUARE, "points": [[0, 0, 0], [1, 0], [1, 1]]},
                                 {**SQUARE, "points": [[0, 0], [1, 0], [True, 1]]}])
def test_a_bad_shape_is_refused_by_a_section_and_dropped_by_a_banner(bad):
    project = side_by_side()
    project["sections"][0]["shape"] = bad
    with pytest.raises(ValueError, match="section 'pic'"):
        validate_layout(project)
    assert layout.merge({}, {"custom1": {"shape": bad}})["custom1"].shape is None


def test_a_good_shape_is_kept():
    assert layout.merge({}, {"custom1": {"shape": SQUARE}})["custom1"].shape == SQUARE


def test_a_shaped_banner_is_clipped_and_a_plain_one_is_unchanged():
    from services.hudtheme import cards, model

    theme = model.load_theme("light")
    plain = layout.merge({}, {"custom1": {"w": 200, "h": 100, "items": []}})["custom1"]
    html = cards.custom_card(theme, plain, {}).html
    assert "clip-path" not in html and "<polygon" not in html
    shaped = cards.custom_card(theme, plain._replace(shape={"kind": "ellipse"}), {}).html
    assert "clip-path:polygon(100px 0px," in shaped and "<polygon" in shaped
