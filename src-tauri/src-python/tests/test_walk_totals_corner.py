"""Walk overview: the totals sit bottom right, and the closing summary card goes top right, level with the title."""
from types import SimpleNamespace

import numpy as np

from services.vdoprocessing.spatial_renderer.overview import WalkOverview


def test_the_summary_card_goes_top_right_when_the_totals_hold_the_bottom():
    w, h = 1920, 1080
    totals = SimpleNamespace(box=(1400.0, 940.0, 1890.0, 1050.0))
    renderer = SimpleNamespace(
        _walk_modes_art=np.full((100, 400, 4), 255, np.uint8),
        graphics=SimpleNamespace(
            hud=SimpleNamespace(stopby_notice_box=lambda *a: (0, 900, 300, 1000), route_progress_rail_height=lambda h: 40)),
    )
    walk = WalkOverview(renderer)
    walk._ov_walk_theme = lambda *a: SimpleNamespace(
        cards={"title": SimpleNamespace(box=(33.0, 40.0, 880.0, 197.0)), "totals": totals})
    card, reserved = walk._ov_reserved_boxes(None, w, h)
    assert renderer._summary_place == {"corner": "top_right", "margin": 30, "margin_y": 40}
    assert reserved[0] == (1490.0, 40.0, 1890.0, 140.0)
