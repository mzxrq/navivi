"""A mid-video and the last overview frame of each style (CPU, plain background, bundled fonts)."""

import json

import cv2
import numpy as np
import pytest

from services import tuning
from services.mapfetcher.graphicengine import GraphicsEngine
from services.vdoprocessing.spatial_renderer import SpatialRenderer
from services.vdoprocessing.vdoexporter import VideoExporter
from tests import golden
from tests.golden import check_image


# walk: walker out, stop-by notice up; map: a leg card showing; course: trace under way, stop cards up
MID_FRAME = {"walk": 80, "map": 130, "course": 50}


@pytest.mark.parametrize("style", tuning.OVERVIEW_STYLES)
def test_the_overview_frames_are_unchanged(style, tmp_path, monkeypatch):
    kept, write = {}, VideoExporter.write

    def keep(video, frame):  # the frame as handed to the encoder, before any lossy step
        if video.frames_written == MID_FRAME[style]:
            kept["mid"] = frame.copy()
        kept["last"] = frame.copy()
        write(video, frame)

    monkeypatch.setattr(VideoExporter, "write", keep)
    background = tmp_path / "background.png"
    cv2.imwrite(str(background), np.full((720, 1280, 3), 200, np.uint8))
    points = [(140, 420), (340, 240), (560, 480), (700, 200), (900, 420), (1130, 300)]
    names = ["Start", "Harbor", "Old Fort", "Viewpoint", "Shrine", "Goal"]
    popups = [{"label": n, "triggered": False, "arrived": False} for n in names]
    for i, popup in enumerate(popups):
        if i != 4:  # one place without a photo: pin only
            photo = tmp_path / f"photo{i}.png"
            cv2.imwrite(str(photo), np.full((90, 160, 3), (40 * i, 120, 200 - 30 * i), np.uint8))
            popup["popup_image"] = str(photo)
    popups[3]["is_stopby"] = True
    config = {"overview_style": style, "duration": 2.0, "enable_ending_highlight": False, "pause": 0.5,
              "summary_hold": 0.5, "overview_audio_seconds": 12.0,
              "overview_cue_seconds": {"start": 1.0, "1": 2.0, "2": 4.0, "end": 8.0, "extras": 9.0}}
    (tmp_path / "out").mkdir()
    renderer = SpatialRenderer(config, GraphicsEngine(), tmp_path / "out")
    waypoints = [{"id": f"w{i}", "label": n, "lat": 35.0 + 0.002 * (i % 2), "lng": 139.0 + 0.004 * i,
                  "routeMode": "walking", "isStopBy": i == 3} for i, n in enumerate(names)]
    for popup, wp in zip(popups, waypoints):
        popup.update(id=wp["id"], lat=wp["lat"], lng=wp["lng"])  # what ties a pop-up to its leg
    job = tmp_path / "job_config.json"
    job.write_text(json.dumps({"waypoints": waypoints}), encoding="utf-8")
    config["res_route_path"] = str(job)  # the map style's leg cards read their facts from here
    # never read a job_config.json from the folders above
    renderer._get_job_config = lambda: {"waypoints": waypoints}

    renderer.walk.render_overview(
        str(background), points, names, popups, 10,
        summary={"total_distance_km": 4.2, "total_duration_seconds": 5400},
        point_modes=["walking"] * len(points),
    )

    check_image(f"overview_{style}_mid.png", kept["mid"])
    check_image(f"overview_{style}.png", kept["last"])


def test_a_golden_image_allows_rounding_but_not_a_change(tmp_path, monkeypatch):
    monkeypatch.delenv("NAVIVI_UPDATE_GOLDENS", raising=False)
    monkeypatch.setattr(golden, "GOLDEN", tmp_path)
    cv2.imwrite(str(tmp_path / "a.png"), np.full((4, 4, 3), 100, np.uint8))

    check_image("a.png", np.full((4, 4, 3), 102, np.uint8))  # another CPU's float rounding
    with pytest.raises(AssertionError, match="16 pixels differ"):
        check_image("a.png", np.full((4, 4, 3), 103, np.uint8))
