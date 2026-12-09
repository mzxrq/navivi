"""Renders small made-up scenarios with one source tree and hashes every frame, so two trees can be compared
(tests/framediff_compare.py). Standard library only apart from what the app already needs; it never imports `tests`.

    git archive <commit> src-tauri/src-python | tar -x -C <tmp>      # the old tree
    python tests/framediff.py <tmp>/src-tauri/src-python old.json [filter]
    python tests/framediff.py src-tauri/src-python new.json [filter]
    python tests/framediff_compare.py old.json new.json              # exit 1 on any difference

`filter` is a substring of a scenario name. Each scenario runs in its own process, because some renderer caches are
module-level and one render can leak into the next. Overviews are CPU only (plain background, no map key or GPU); the
leg scenarios use the stand-in browser of tests/leg_trace.py, so a "frame" there is what the recorder handed the encoder.
The clips_cpu scenario makes the CPU photo clips through services/vdoprocessing/clips, with a made-up depth map and no
LaMa model, so it needs no download. The GPU effects (Wan, LTX, AI surroundings) are not covered.
Run a tree twice and compare the two files before trusting a difference: that proves the hashes are stable.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OVERVIEWS = {"overview_walk": ("walk", None), "overview_map": ("map", None), "overview_course": ("course", None),
             "overview_course_themed": ("course", {"theme": "sea", "layout": {}})}
LEGS = ("leg_plain", "leg_stopby_and_cues", "leg_short_and_slow_arrival")
CLIPS = "clips_cpu"
# preset -> zoom style. "none" is the still photo; panright and zoomin are flat parallax slides, walkin and walkback
# warp by depth; "dolly" sends the zooms through the jump cut effect to the 3D move. The "jumpcut" style itself is not
# here: its ffmpeg graph fails (the two shots differ in pixel aspect), so there is nothing to compare yet.
CLIP_CASES = (("none", "ltxv"), ("panright", "ltxv"), ("zoomin", "ltxv"), ("walkin", "ltxv"), ("walkback", "ltxv"),
              ("zoomin", "dolly"), ("zoomout", "dolly"))
NAMES = [*OVERVIEWS, *LEGS, CLIPS]


def _sha(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()[:16]


def _overview(style: str, hud, work: Path) -> list:
    import cv2
    import numpy as np

    from services.mapfetcher.graphicengine import GraphicsEngine
    from services.vdoprocessing.spatial_renderer import SpatialRenderer
    from services.vdoprocessing.vdoexporter import VideoExporter

    hashes, write = [], VideoExporter.write

    def keep(video, frame):  # the frame as handed to the encoder, before any lossy step
        hashes.append(_sha(frame.tobytes()))
        write(video, frame)

    VideoExporter.write = keep
    background = work / "background.png"
    cv2.imwrite(str(background), np.full((720, 1280, 3), 200, np.uint8))
    points = [(140, 420), (340, 240), (560, 480), (700, 200), (900, 420), (1130, 300)]
    names = ["Start", "Harbor", "Old Fort", "Viewpoint", "Shrine", "Goal"]
    popups = [{"label": n, "triggered": False, "arrived": False} for n in names]
    for i, popup in enumerate(popups):
        if i != 4:  # one place without a photo: pin only
            photo = work / f"photo{i}.png"
            cv2.imwrite(str(photo), np.full((90, 160, 3), (40 * i, 120, 200 - 30 * i), np.uint8))
            popup["popup_image"] = str(photo)
    popups[3]["is_stopby"] = True
    config = {"overview_style": style, "duration": 2.0, "enable_ending_highlight": False, "pause": 0.5,
              "summary_hold": 0.5, "overview_audio_seconds": 12.0,
              "overview_cue_seconds": {"start": 1.0, "1": 2.0, "2": 4.0, "end": 8.0, "extras": 9.0}}
    if hud:
        config["hud"] = hud
    (work / "out").mkdir()
    renderer = SpatialRenderer(config, GraphicsEngine(), work / "out")
    waypoints = [{"id": f"w{i}", "label": n, "lat": 35.0 + 0.002 * (i % 2), "lng": 139.0 + 0.004 * i,
                  "routeMode": "walking", "isStopBy": i == 3} for i, n in enumerate(names)]
    for popup, wp in zip(popups, waypoints):
        popup.update(id=wp["id"], lat=wp["lat"], lng=wp["lng"])
    job = work / "job_config.json"
    job.write_text(json.dumps({"waypoints": waypoints}), encoding="utf-8")
    config["res_route_path"] = str(job)
    renderer._get_job_config = lambda: {"waypoints": waypoints}  # never read a job_config.json from folders above
    renderer.walk.render_overview(
        str(background), points, names, popups, 10,
        summary={"total_distance_km": 4.2, "total_duration_seconds": 5400},
        point_modes=["walking"] * len(points))
    return hashes


class _Patch:
    """The one method of pytest's monkeypatch that tests/leg_trace.py uses."""

    @staticmethod
    def setattr(target, value, *rest):
        if isinstance(target, str):
            module, _, name = target.rpartition(".")
            target = importlib.import_module(module)
        else:
            name = value
            value = rest[0]
        setattr(target, name, value)


def _leg(name: str, work: Path) -> list:
    import cv2
    import numpy as np

    spec = importlib.util.spec_from_file_location("framediff_leg_trace", HERE / "leg_trace.py")
    leg_trace = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(leg_trace)
    from services.vdoprocessing.pydeckrecorder.pedestrian import render_residential_leg_pydeck

    def photo(stem, shade):
        path = work / f"{stem}.jpg"
        cv2.imwrite(str(path), np.full((90, 160, 3), shade, np.uint8))
        return str(path)

    dest, spot = photo("dest", 120), photo("spot", 180)
    leg = [(34.4400 + i * 0.0002, 135.7300 + (i % 7) * 0.0001) for i in range(40)]
    extra = {
        "leg_plain": {},
        "leg_stopby_and_cues": dict(
            dest_popup_image=dest, dest_image_display="pip", hold_end_card=True, arrival_wait_seconds=2.0,
            route_chain=["Temple", "Shrine"], stopby_chain=[["Tea house", 1, 34.4440, 135.7303]],
            landmarks=[{"lat": 34.4440, "lon": 135.7303, "label": "Tea house", "popup_image": spot,
                        "connect_to_route": True},
                       {"lat": 34.4420, "lon": 135.7302, "label": "Old gate", "popup_image": spot}],
            pace_cues={}, leg_elevations=[100.0 + i * 3 for i in range(40)]),
        "leg_short_and_slow_arrival": dict(target_duration_seconds=6.0, arrival_slow_seconds=1.5,
                                           arrival_hold_seconds=1.0),
    }[name]
    trace = leg_trace.Trace()
    leg_trace.install(_Patch, trace)
    out = work / name / "02_waypoint_01_Shrine.mp4"
    out.parent.mkdir()
    render_residential_leg_pydeck(list(leg), "Shrine", str(out), fps=6, output_size=(640, 360),
                                  mapbox_key="pk.test", **extra)
    return [_sha(e.encode()) for e in trace.events]


class _Encoder:
    """Stands in for the ffmpeg process parallax_generator pipes its frames to: hashes each one."""

    def __init__(self, hashes: list, out: str):
        self.stdin, self._hashes, self._out = self, hashes, out

    def write(self, frame: bytes) -> None:
        self._hashes.append(_sha(frame))

    def close(self) -> None:
        Path(self._out).write_bytes(b"clip")

    def wait(self) -> int:
        return 0

    def kill(self) -> None:
        pass


def _clips(work: Path) -> list:
    import types

    import cv2
    import numpy as np

    from services import tuning
    from services.vdoprocessing import clips, parallax_generator

    hashes: list = []

    def depth(image):  # near at the bottom and in the middle, like a path into a scene
        w, h = image.size
        y, x = np.mgrid[0:h, 0:w].astype(np.float32)
        return {"depth": 255 * (0.7 * y / h + 0.3 * (1 - np.abs(x / w - 0.5) * 2))}

    parallax_generator._depth_pipe, parallax_generator._lama = depth, False
    parallax_generator.subprocess = types.SimpleNamespace(
        PIPE=subprocess.PIPE, Popen=lambda cmd, **_: _Encoder(hashes, cmd[-1]))
    tuning.ATTRACTION_AI_SURROUNDINGS = False  # never the GPU, even on a machine that has one

    y, x = np.mgrid[0:720, 0:1280]
    picture = np.dstack([x % 256, y % 256, (x + y) // 8 % 256]).astype(np.uint8)
    for i in range(6):
        cv2.circle(picture, (140 + i * 200, 360 + (i % 2) * 120), 60, (255 - i * 40, 90, i * 40), -1)
    photo = work / "photo.jpg"
    cv2.imwrite(str(photo), picture)

    for preset, style in CLIP_CASES:
        tuning.ATTRACTION_ZOOM_STYLE = style
        tuning.ATTRACTION_JUMP_CUT_PRESETS = ("zoomin", "zoomout") if style == "dolly" else ()
        out = work / f"{preset}-{style}.mp4"
        piped = len(hashes)
        made = clips.render(clips.Request(str(photo), str(out), 1.0, preset,
                                          wants_cpu=lambda: style != "dolly"))
        if made != str(out):
            raise RuntimeError(f"no clip for {preset} ({style})")
        if len(hashes) == piped:  # made by ffmpeg itself (the still photo): read the frames back
            video = cv2.VideoCapture(str(out))
            while (frame := video.read())[0]:
                hashes.append(_sha(frame[1].tobytes()))
            video.release()
        if len(hashes) == piped:
            raise RuntimeError(f"no frames for {preset} ({style})")
    return hashes


def run_one(src: Path, name: str, out_file: Path) -> None:
    sys.path.insert(0, str(src))
    os.chdir(src)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        if name in OVERVIEWS:
            hashes = _overview(*OVERVIEWS[name], work)
        elif name == CLIPS:
            hashes = _clips(work)
        else:
            hashes = _leg(name, work)
    out_file.write_text(json.dumps({"hashes": hashes}), encoding="utf-8")


def main(argv: list) -> int:
    if len(argv) >= 5 and argv[1] == "--one":  # child: <src> <name> <result file>
        run_one(Path(argv[2]), argv[3], Path(argv[4]))
        return 0
    if len(argv) < 3:
        print(__doc__)
        return 2
    src, out, wanted = Path(argv[1]).resolve(), Path(argv[2]), argv[3] if len(argv) > 3 else ""
    if not (src / "services").is_dir():
        print(f"not a src-python folder: {src}")
        return 2
    results, failed = {}, 0
    for name in (n for n in NAMES if wanted in n):
        with tempfile.TemporaryDirectory() as tmp:
            result = Path(tmp) / "result.json"
            done = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--one", str(src), name, str(result)],
                                  cwd=src, env={**os.environ, "PYTHONIOENCODING": "utf-8"}, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if done.returncode or not result.exists():
                failed += 1
                results[name] = {"error": (done.stderr or done.stdout)[-800:]}
                print(f"{name}: FAILED\n{results[name]['error']}")
            else:
                results[name] = json.loads(result.read_text(encoding="utf-8"))
                print(f"{name}: {len(results[name]['hashes'])} frames")
    out.write_text(json.dumps(results, indent=1), encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
