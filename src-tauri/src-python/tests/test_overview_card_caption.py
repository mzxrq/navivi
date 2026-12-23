"""settings.overview_card_caption: the overview's caption photo cards, on only for a project that has it."""

from types import SimpleNamespace

from services.mapfetcher.graphicengine import popup_caption
from services.mapfetcher.graphicengine.popup_box import CardPainter
from services.vdoprocessing.overview_model import CardSpot, CardStyle
from services.vdoprocessing.videopipeline.render_look import look_options


def _card(label, scale=1.0):
    popup = {"label": label}
    CardStyle.stamp(popup, named_card=True, spot_label=True)
    CardSpot.stamp(popup, card_scale=scale, stay_scale=1.0)
    return popup


def _painter(caption):
    painter = CardPainter(SimpleNamespace(font_size=20))
    painter.name_inside, painter.caption = True, caption
    return painter


def test_only_a_project_with_the_setting_gets_it():
    assert not popup_caption.applies(_painter(None), _card("a"))
    assert popup_caption.applies(_painter({"boxes": {}}), _card("a"))
    assert _painter(None).beside_card_footprint(1.0) == (210, 118)
    assert _painter({"boxes": {}}).beside_card_footprint(1.0) == (210, 224)
    assert "overview_card_caption" not in look_options({})
    assert look_options({"overview_card_caption": {"boxes": {}}})["overview_card_caption"] == {"boxes": {}}


def test_a_place_can_move_or_fix_its_card():
    painter = _painter({"boxes": {"a": {"dy": 45}, "b": {"box": [1310, 625, 190, 190]}}})
    assert popup_caption.geometry(painter, _card("a"), (100, 200, 250, 118), 1080) == (100, 245, 250, 224)
    assert popup_caption.geometry(painter, _card("b"), (100, 200, 250, 118), 1080) == (1310, 625, 190, 190)
    assert popup_caption.geometry(painter, _card("b", 0.5), (100, 200, 250, 118), 1080) == (1357, 672, 95, 95)


def test_the_look_options_carry_the_caption_and_stop_photo_settings():
    from services.vdoprocessing.videopipeline.render_look import look_options

    options = look_options({"overview_card_caption": {"boxes": {}}, "stopby_photo_width": 440})
    assert options["overview_card_caption"] == {"boxes": {}} and options["stopby_photo_width"] == 440
    assert "overview_card_caption" not in look_options({})
