"""Pins the overview card layout as literals before it reads and writes through CardSpot (plan Task 3, Phase 1)."""
from types import SimpleNamespace

from services.vdoprocessing.overview_model import CardSpot
from services.vdoprocessing.spatial_renderer.pins import PinPainter
from services.vdoprocessing.spatial_renderer.card_stage import CardStage
from services.vdoprocessing.spatial_renderer.card_layout import CardLayout


class _Layout(CardLayout):
    pass


def _size(scale=1.0, *a, **k):
    return int(210 * scale), int(170 * scale)


def _layout():
    layout = _Layout()
    layout.config = {}
    layout.graphics = SimpleNamespace(marker_radius=20, cards=SimpleNamespace(beside_card_footprint=_size))
    layout.pins = PinPainter(layout.graphics)
    return layout


def _pins(n):
    return [{"x": 120 + (i % 10) * 180, "y": 120 + (i // 10) * 150, "index": i, "data": {}} for i in range(n)]


def test_ring_layout_pinned():
    cards = _layout().ring._layout_ring_cards(_pins(6), 1920, 1080)
    got = [(c["beside_box"], c["card_scale"]) for c in cards]
    assert got == [
        ((16, 136), 1.1344489375042963),
        ((16, 352), 1.1344489375042963),
        ((304, 136), 1.1344489375042963),
        ((588, 136), 1.1344489375042963),
        ((848, 136), 1.1344489375042963),
        ((1108, 24), 1.1344489375042963),
    ]


def test_active_card_boxes_pinned():
    baked = [
        {"popup": {"stay_box": (10, 20), "stay_scale": 0.5}},                      # fixed spot
        {"popup": {"beside_box": (100, 200), "card_scale": 1.0}},                  # beside only
        {"popup": {"beside_box": None}},                                           # no spot yet
        {"popup": {"stay_box": (1, 2), "stay_scale": 0.5, "big": True,            # big: beside values
                   "beside_box": (3, 4), "card_scale": 2.0}},
    ]
    assert CardStage(_layout())._active_card_boxes(baked) == [
        (10, 20, 115, 105),
        (100, 200, 310, 370),
        (3, 4, 423, 344),
    ]


def test_active_card_boxes_sees_a_stamp_made_after_a_typed_read():
    # The typed object is a snapshot; the dict is still what the layout reads, so a later stamp must show up.
    popup = {"beside_box": (1, 1), "card_scale": 1.0}
    spot = CardSpot.from_popup(popup)
    popup["beside_box"] = (5, 6)
    assert CardStage(_layout())._active_card_boxes([{"popup": popup}]) == [(5, 6, 215, 176)]
    assert spot.beside_box == (1, 1)
