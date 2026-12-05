"""Graphics Engine Service, split by concern:

- base.py: __init__, font/image loading, shared constants (_GraphicsEngineBase)
- drawing.py: route line + waypoint pin drawing (RouteDrawer, `engine.draw`)
- sprites.py: sprite blitting and cached walker/vehicle icon sprites (Sprites, `engine.sprites`)
- icons.py: small vector mode icons for the summary card (ModeIcons, `engine.icons`)
- popup_box.py: cinematic pause overlay + popup/HUD card rendering (CardPainter, `engine.cards`);
  its leader lines are in leader.py, its pill badges in pill_badge.py
- fullscreen.py: fullscreen popup transition, B-roll playback, consolidated
  freeze/scale/hold/fade sequence (FullscreenPopup, `engine.fullscreen`)
- cards.py: end-of-video summary stat card + generic card compositing (SummaryCards, `engine.summary`)
- hud.py: top bar, notices, progress rail, top banner (HudPainter, `engine.hud`)

`GraphicsEngine` holds one object per concern.
"""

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
