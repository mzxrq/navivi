"""Pins the card painter's geometry and drawn pixels as literals before it reads through the typed model (plan Task 8).

Hashes are of the whole 1920x1080 frame after render_popup_box, captured from the painter before the typed reads.
"""
import hashlib

import cv2
import numpy as np
import pytest

from services.mapfetcher.graphicengine import GraphicsEngine


@pytest.fixture
def photo(tmp_path):
    path = tmp_path / "p.jpg"
    cv2.imwrite(str(path), np.full((606, 910, 3), (60, 90, 140), dtype=np.uint8))
    return str(path)


def _cases(photo):
    base = {"data": {"popup_image": photo}, "label": "Test shrine", "x": 900, "y": 500}
    return {
        "beside_stay": ({**base, "beside_box": (100, 200), "card_scale": 1.0, "border_color": (10, 200, 30),
                         "leader_from": (900, 500), "draw_leader_line": True},
                        (100, 200, 210, 118), "720442f6872773ee"),
        "beside_straight": ({**base, "beside_box": (1200, 300), "card_scale": 1.25, "leader_straight": True,
                             "leader_dashed": True, "leader_line_width": 2, "leader_line_color": (200, 0, 0),
                             "draw_leader_line": True},
                            (1200, 300, 262, 147), "dc4a1aadaac8cfed"),
        "corner": ({**base, "hud_corner": "tr", "card_scale": 0.8},
                   (940, 453, 168, 94), "72743c99a18d5743"),
    }


@pytest.mark.parametrize("name", ["beside_stay", "beside_straight", "corner"])
def test_geometry_and_pixels_pinned(photo, name):
    popup, geometry, pixel_hash = _cases(photo)[name]
    engine = GraphicsEngine()
    assert engine.cards.popup_card_geometry(popup, 1920, 1080) == geometry
    frame = np.full((1080, 1920, 3), (200, 150, 100), dtype=np.uint8)
    out = engine.cards.render_popup_box(frame, popup, alpha=1.0)
    assert hashlib.sha256(out.tobytes()).hexdigest()[:16] == pixel_hash


def test_pill_badge_geometry_and_pixels_pinned(photo):
    # The recap's pill badge (plan Part B): geometry and drawn pixels captured before the painter reads change.
    engine = GraphicsEngine()
    popup = {"data": {"popup_image": photo}, "label": "Pill stop", "x": 900, "y": 500,
             "is_pill_badge": True, "pill_scale": 1.0, "beside_box": (300, 200), "card_scale": 1.0,
             "leader_straight": True, "border_color": (20, 160, 60), "draw_leader_line": True,
             "recap_line_color": (200, 40, 40)}
    assert engine.cards.popup_card_geometry(popup, 1920, 1080) == (300, 200, 48, 367)
    frame = np.full((1080, 1920, 3), (200, 150, 100), dtype=np.uint8)
    out = engine.cards.render_popup_box(frame, popup, alpha=1.0)
    assert hashlib.sha256(out.tobytes()).hexdigest()[:16] == "7e9bb2e0f130bd12"
