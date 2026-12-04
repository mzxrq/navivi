"""A long name widens its card (not taller), and the free layout gives that card its own width."""
from services.mapfetcher.graphicengine.popup_box import _PopupBoxMixin as Box
from services.vdoprocessing.spatial_renderer.card_spots import place_cards


def test_each_pin_may_have_its_own_card_width():
    boxes = place_cards([(500, 500), (1400, 500)], 1920, 1080, None, None, 14.0, [308, 250], 141)
    assert [x1 - x0 for x0, _, x1, _ in boxes] == [308, 250]


def test_the_photo_fills_a_widened_card():
    import numpy as np

    assert Box._cover_fit(np.zeros((90, 160, 3), np.uint8), 308, 141).shape[:2] == (141, 308)
