# Notes: .agents/pymap/services/mapfetcher/graphicengine/__init__.md

from .base import _GraphicsEngineBase
from .cards import SummaryCards
from .drawing import RouteDrawer
from .fullscreen import FullscreenPopup
from .hud import HudPainter
from .icons import ModeIcons
from .popup_box import CardPainter
from .sprites import Sprites


class GraphicsEngine(
    _GraphicsEngineBase,
):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.draw = RouteDrawer(self)
        self.sprites = Sprites(self)
        self.icons = ModeIcons(self)
        self.fullscreen = FullscreenPopup(self)
        self.summary = SummaryCards(self)
        self.cards = CardPainter(self)
        self.hud = HudPainter(self)


__all__ = ["GraphicsEngine"]
