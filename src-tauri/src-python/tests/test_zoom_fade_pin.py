"""Pins the zoom card fade as literals (plan Part B: the zoom path is pinned before the painter changes)."""
import pytest

from services.vdoprocessing.spatial_renderer.layout_geometry import zoom_card_alphas


@pytest.mark.parametrize("t, expected", [
    (0.0, (1.0, 0.0)),
    (0.25, (0.5, 0.0)),
    (0.5, (0.0, 0.0)),
    (0.75, (0.0, 0.5)),
    (1.0, (0.0, 1.0)),
])
def test_zoom_card_alphas_pinned(t, expected):
    assert zoom_card_alphas(t) == expected
