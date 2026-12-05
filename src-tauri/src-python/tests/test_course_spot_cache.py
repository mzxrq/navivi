"""A course render must not start with what the one before it cached (the scene's id() can be reused)."""
import pytest

from services.vdoprocessing.spatial_renderer import SpatialRenderer, course


class _Stop(Exception):
    pass


def test_a_course_render_starts_with_empty_spot_caches(monkeypatch):
    def stop(_path):
        raise _Stop

    monkeypatch.setattr(course, "_drawn_path", stop)  # the caches must be empty before any drawing starts
    renderer = SpatialRenderer.__new__(SpatialRenderer)
    renderer.config = {}
    renderer.course._spot_centers = {(1, 1): (0.0, 0.0)}
    renderer.course._zoom_card_sides = {(1, None): (0, 0, 1.0)}
    monkeypatch.setitem(course._SPOT_SCHEDULES, 1, [(1, 0.0, 1.0)])

    with pytest.raises(_Stop):
        renderer.course._render_course_overview(None, 0, 0, 30, [], None, None, None, 0.0, [], None, None, "x.mp4")

    assert not course._SPOT_SCHEDULES
    assert not renderer.course.__dict__.get("_spot_centers")
    assert not renderer.course.__dict__.get("_zoom_card_sides")
