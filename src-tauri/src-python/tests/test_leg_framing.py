"""A walk's route sits in the middle of the frame."""

import pandas as pd
import pytest

from services.vdoprocessing.pydeckrecorder.leg_camera import _project_lonlat_to_px
from services.vdoprocessing.pydeckrecorder.pedestrian import _leg_framing

SIZE = (1920, 1080)


class _Cards:
    def __init__(self, *boxes):
        self.boxes = boxes

    def margins(self, frame, top, bottom):
        return top, bottom

    def cards_room(self, frame):
        return list(self.boxes)


def _ends_px(df, stop_row=None, themed=None):
    marks = [] if stop_row is None else [
        {"lat": df.lat[stop_row], "lon": df.lon[stop_row], "connect_to_route": True, "popup_image": "x.jpg"}]
    _, _, lat, lon, zoom, *_ = _leg_framing(themed, SIZE, 0, df, marks, None, 0.0, None)
    return [_project_lonlat_to_px(df.lon[i], df.lat[i], lon, lat, zoom, SIZE)[0] for i in (0, len(df) - 1)]


def _walk(length_deg):
    return pd.DataFrame({"lat": [34.342 - i * 1e-5 for i in range(41)], "lon": [135.374 + i * length_deg / 40 for i in range(41)]})


@pytest.mark.parametrize("themed", [None, _Cards((36, 40, 900, 218))])
def test_a_stop_by_near_the_start_does_not_push_the_route_aside(themed):
    assert sum(_ends_px(_walk(0.004), 3, themed)) / 2 == pytest.approx(960, abs=2)


def test_a_long_walk_still_opens_on_its_first_stretch():
    start, end = _ends_px(_walk(0.04), 3)
    assert 0 < start < 960 and end > 1920


def test_a_card_over_a_pin_widens_the_view_before_moving_the_route_far():
    start, end = _ends_px(_walk(0.012), None, _Cards((0, 0, 330, 1080)))
    assert start > 330 and abs((start + end) / 2 - 960) < 150


def test_a_walk_of_a_few_dozen_metres_is_long_enough_on_screen_to_follow():
    df = pd.DataFrame({"lat": [34.342 - i * 5e-6 for i in range(41)], "lon": [135.374 + i * 6e-6 for i in range(41)]})
    start, end = _ends_px(df, 3)
    assert 300 < end - start < 1500
