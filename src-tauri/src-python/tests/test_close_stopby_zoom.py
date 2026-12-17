"""A leg zooms in for stop-bys bunched too close together to read at the whole-leg framing."""
import pandas as pd

from services.vdoprocessing.pydeckrecorder.leg_camera import _close_stopby_view, _fit_view_for_path

SIZE = (1920, 1080)
M = 1 / 111_320.0  # a metre of latitude, in degrees
DF = pd.DataFrame({"lat": [34.0 + k * 5 * M for k in range(81)], "lon": [135.0] * 81})  # a 400 m walk north


def lm(metres):
    return {"lat": 34.0 + metres * M, "lon": 135.0}


def view(stopbys, camera=None):
    camera = camera or _fit_view_for_path(DF["lon"].tolist(), DF["lat"].tolist(), SIZE, bottom_margin_px=200, top_margin_px=186)
    return camera, _close_stopby_view(DF, 0, stopbys, camera, SIZE, 0.0, (186, 200))


def test_zooms_in_on_stopbys_bunched_at_the_start():
    camera, close = view([lm(15), lm(70)])
    assert close is not None and close[2] >= camera[2] + 1.0
    assert 34.0 - 100 * M < close[1] < 34.0 + 150 * M  # centered on them, not on the whole walk


def test_takes_in_the_close_ones_and_not_the_far_one():
    _, both = view([lm(15), lm(70)])
    _, with_far = view([lm(15), lm(70), lm(360)])
    assert with_far == both


def test_no_zoom_when_the_first_stopby_is_far():
    assert view([lm(330)])[1] is None


def test_no_zoom_without_stopbys_or_when_already_close():
    assert view([])[1] is None
    camera, close = view([lm(15), lm(70)])
    assert view([lm(15), lm(70)], camera=close)[1] is None


def test_never_past_the_leg_zoom_cap():
    from services import tuning
    _, close = view([lm(10)])
    assert close[2] <= tuning.LEG_CLOSE_STOPBY_MAX_ZOOM


def test_the_start_zoom_plays_inside_the_wait_for_the_voice():
    import asyncio
    from types import SimpleNamespace

    from services.vdoprocessing.pydeckrecorder.leg_walk import Walker

    written, played = [], []

    async def write_frame(frame):
        written.append(frame)

    async def play_views(views):
        played.extend(views)

    def walker(close):
        w = object.__new__(Walker)
        w.clip = SimpleNamespace(fps=30, write_frame=write_frame)
        w.state = SimpleNamespace(camera=(135.0, 34.0, 17.0))
        w.frame_state = {"last": b"last"}
        w.zoomed_at_start = False
        w._close_view = lambda index: close
        w._play_views = play_views
        return w

    w = walker((135.0, 34.0, 19.0))
    assert asyncio.run(w.zoom_in_while_waiting(90))
    assert len(played) == 30 and len(written) == 60 and w.zoomed_at_start
    assert not asyncio.run(walker((135.0, 34.0, 19.0)).zoom_in_while_waiting(5))
    assert not asyncio.run(walker(None).zoom_in_while_waiting(90))
    assert len(played) == 30 and len(written) == 60
