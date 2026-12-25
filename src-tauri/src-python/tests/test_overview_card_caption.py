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
    assert _painter({"boxes": {}}).beside_card_footprint(1.0) == (210, 210)
    assert "overview_card_caption" not in look_options({})
    assert look_options({"overview_card_caption": {"boxes": {}}})["overview_card_caption"] == {"boxes": {}}


def test_a_place_can_move_or_fix_its_card():
    painter = _painter({"boxes": {"a": {"dy": 45}, "b": {"box": [1310, 625, 190, 190]}}})
    assert popup_caption.geometry(painter, _card("a"), (100, 200, 250, 118), 1080) == (100, 245, 250, 210)
    assert popup_caption.geometry(painter, _card("b"), (100, 200, 250, 118), 1080) == (1310, 625, 190, 190)
    assert popup_caption.geometry(painter, _card("b", 0.5), (100, 200, 250, 118), 1080) == (1357, 672, 95, 95)


def test_the_look_options_carry_the_caption_and_stop_photo_settings():
    from services.vdoprocessing.videopipeline.render_look import look_options

    options = look_options({"overview_card_caption": {"boxes": {}}, "stopby_photo_width": 440})
    assert options["overview_card_caption"] == {"boxes": {}} and options["stopby_photo_width"] == 440
    assert "overview_card_caption" not in look_options({})


def test_a_long_name_takes_two_lines_to_stay_large():
    def lines(name, width=90):
        return popup_caption.name_lines(name, width, 1.0, lambda size: size, lambda text, size: len(text) * size)

    assert lines("塔ノ滝") == (["塔ノ滝"], 30)
    assert lines("犬鳴大橋") == (["犬鳴大橋"], 22)
    assert lines("身代わり不動明王") == (["身代わり", "不動明王"], 22)
    assert lines("七宝瀧寺 本堂") == (["七宝瀧寺", "本堂"], 22)


def test_a_place_can_be_left_out():
    places = [{"label": "a"}, {"label": "b"}, {}]
    assert popup_caption.shown({"boxes": {"a": {"hide": True}, "b": {"dy": 4}}}, places) == places[1:]
    assert popup_caption.shown(None, places) == places


def test_a_place_visited_three_times_shows_once_with_the_photo_of_its_last_visit():
    def visit(photo, **where):
        return {"label": "a", "order": where.pop("order", 4), "data": {"popup_image": photo, **where}}

    places = [visit("1.jpg"), visit("2.jpg", is_stopby=True, stopby_label="+9"), visit("3.jpg", is_stopby=True, stopby_label="+10")]
    boxes = {"a#4": {"photo_of": "a#+10"}, "a#+9": {"hide": True}, "a#+10": {"hide": True}}
    assert popup_caption.shown({"boxes": boxes}, places) == [visit("3.jpg")]
    assert places[0]["data"]["popup_image"] == "1.jpg"


def test_places_that_share_a_name_are_told_apart_by_their_number():
    painter = _painter({"boxes": {"a": {"dy": 45}, "a#+8": {"box": [10, 20, 140, 140]}}})
    card = _card("a")
    CardStyle.stamp(card, card_badge=("+8", (0, 0, 0)))
    assert popup_caption.geometry(painter, card, (100, 200, 250, 118), 1080) == (10, 20, 140, 140)
    assert popup_caption.geometry(painter, _card("a"), (100, 200, 250, 118), 1080)[1] == 245
