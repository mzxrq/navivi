"""storyboards stop_card_spotlight: the walk pops a passed stop's card at its own size with the name inside."""
from types import SimpleNamespace

from services.vdoprocessing.spatial_renderer.card_layout import CardLayout
from services.vdoprocessing.storyboard import of


def test_the_walk_names_its_normal_card_and_the_route_map_keeps_the_spotlight():
    assert of("walk").stop_card_spotlight is False and of("map").stop_card_spotlight is True
    popup = {"stay_box": (10, 10), "stay_scale": 0.8, "named_card": True, "pop_frame": 0}
    hud = CardLayout.walk_card_hud(SimpleNamespace(), popup, 0, 0, None, None)
    assert hud["spot_label"] and hud["card_scale"] == 0.8 and "waiting" not in hud
    assert "spot_label" not in popup  # the ending copies the popup itself


def test_the_closing_zoom_card_matches_the_walks():
    from services.vdoprocessing.spatial_renderer.transitions import _TransitionMixin

    class Renderer(_TransitionMixin):
        class graphics:
            class cards:
                beside_card_footprint = staticmethod(lambda scale=1.0: (int(210 * scale), int(118 * scale)))

        def __init__(self):
            self.layout = SimpleNamespace(_layout_recap_popups=lambda *a: None, _place_cards_above_pins=self._place)

        def _place(self, popups, w, h, cw, ch):
            self.size = (cw, ch)

    featured = {"data": {}, "named_card": True, "stay_scale": 1.25, "name_w": 308}
    renderer = Renderer()
    card = renderer._fresh_highlight_popup(featured, 0, 0, 1920, 1080)
    assert card["spot_label"] and card["card_scale"] == 1.25 and renderer.size == (308, 147)
