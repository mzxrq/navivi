"""The finale before the outro: the last stop's photo appears as a small pinned card first, then that same
card's picture grows to fill the frame — the hand-off into the next beat — before the camera pulls back from
there until the whole route is in view (real map tiles every frame: pydeck_overview's ending push-in, played
backwards). Nothing walks.

It lands on the overview's own recap picture, drawn the same way that screen is: the route in the project's
colour, each stop a pin, and every stop's card laid out by the overview's own layout (pin and card styles, and
whether the photo shrinks, come from storyboards/finale.json). Three things carry the data in as it arrives - the
route unspools backwards out of the close-up, then each badge lands in turn from the first stop on, and the
summary card's distance and time tick up to the real figures. Then the outro cuts in."""

import csv
import json
import re
import tempfile
from functools import partial
from pathlib import Path
from typing import Callable, List, NamedTuple, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageOps

from services import tuning
from services.config.job_config import JobConfigManager
from services.hudtheme import layout
from services.projectfiles import gps_data_dir
from services.vdoprocessing.route_inputs import is_stopby_label
from services.vdoprocessing import storyboard
from services.vdoprocessing.overview_model import BadgeStyle, CardState, CardStyle, LeaderStyle, Place, known

from .helpers import logger, project_video_dir


def route_latlon(project_dir: Path) -> List[Tuple[float, float]]:
    """The walked track as (lat, lon), from the GPS step's csv; [] when it isn't there yet."""
    path = gps_data_dir(project_dir) / "gpsdata.csv"
    out = []
    try:
        with open(path, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                try:
                    out.append((float(row["latitude"]), float(row["longitude"])))
                except (KeyError, TypeError, ValueError):
                    continue
    except OSError:
        return []
    return out


def _ease(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


# The route finishes drawing itself this far into the pull-back, leaving the
# rest of it for the stops' own badges to come in over.
_ROUTE_DRAW_FRACTION = 0.7
# One stop's badge after another, and how long each takes to fade in.
_BADGE_STEP_SECONDS = 0.12
_BADGE_FADE_SECONDS = 0.25
# The summary card's distance and time tick up over this long, finishing with
# the last badge.
_COUNT_UP_SECONDS = 1.1


def _stop_colors(badge: str, settings: dict) -> Tuple[int, int, int]:
    """The RGB a stop's dot takes, by the same roles the overview's pins use
    (pins.py's label_and_color): S green, E purple, a stop-by brown, a
    closed place red, everything else the colour a reached stop's pin ends
    the overview in. Read through render_look's own _project_color, which
    knows the app writes these settings as RGB while the renderers draw in
    BGR — outrocard's reader assumes BGR and hands back the project's own
    colours channel-swapped (its cyan route arrives as orange)."""
    from .render_look import _arrived_marker_color, _project_color

    bgr = tuning.STOPBY_PIN_COLOR if is_stopby_label(badge) else {
        "S": tuning.START_PIN_COLOR,
        "E": tuning.END_PIN_COLOR,
        "×": tuning.CLOSED_PIN_COLOR,
    }.get(badge)
    if bgr is None:
        marker = _project_color(settings, "marker_color", tuning.DEFAULT_MARKER_COLOR)
        bgr = _arrived_marker_color(settings, marker)  # by the recap, every stop has been reached
    return tuple(int(c) for c in reversed(bgr))


def _layout(engine):
    """The overview's pin drawing and card layouts, on this clip's graphics engine."""
    from services.vdoprocessing.spatial_renderer.pins import PinPainter
    from services.vdoprocessing.spatial_renderer.card_layout import CardLayout

    layout = CardLayout()
    layout.config = {}
    layout.graphics = engine
    layout.pins = PinPainter(engine)
    return layout


def _pin_spots(engine, extent, stops, size) -> List[Tuple[float, float]]:
    """Each stop's pin on the frame, overlapping pins nudged apart as the overview's are."""
    from services.mapfetcher.mapgeometry import RouteGeometryProcessor as G

    pins = []
    for stop in stops:
        x, y = G.project_latlon_to_pixel(stop["lat"], stop["lon"], extent, *size)
        pins.append({"x": float(x), "y": float(y), "index": stop.get("index", len(pins)), "data": {}})
    _layout(engine).pins.declutter(pins)
    return [Place.from_popup(p).pin for p in pins]


def _draw_stop_pins(engine, frame, extent, stops, pin_shape: str, spots=None) -> None:
    """Each stop's pin on a BGR frame: the numbered map pin, or a plain dot."""
    h, w = frame.shape[:2]
    r = max(4, int(h // 150))
    dots = _layout(engine) if pin_shape == "dot" else None
    for stop, (x, y) in zip(stops, spots or _pin_spots(engine, extent, stops, (w, h))):
        if -r <= x <= w + r and -r <= y <= h + r:
            color = tuple(reversed(stop["color"]))
            if dots:
                dots.pins.draw_dot_color(frame, int(x), int(y), color)
            else:
                engine.draw.draw_marker(frame, int(x), int(y), number=stop["badge"], color=color)


def _map_frame(
    engine, frame_bgr, extent, route, stops, line_bgr, line_px, drawn: float, pin_shape: str = "teardrop",
) -> Image.Image:
    """One map frame of the pull-back, overlaid the way the overview's recap
    screen is: the route in the project's own colour under a white halo, and
    each stop marked by its numbered pin, or a plain dot (`pin_shape` "dot"); it stays on under the cards.
    `drawn` (0-1) is how much of the
    route is on yet: it unspools BACKWARDS, from the last stop the camera
    opens on toward the start, so the walk replays out of the close-up
    instead of creeping in from off-screen. Each stop's dot lands as the
    line reaches it."""
    h, w = frame_bgr.shape[:2]
    from services.mapfetcher.mapgeometry import RouteGeometryProcessor as G

    frame = frame_bgr.copy()
    upto = max(2, int(len(route) * min(max(drawn, 0.0), 1.0)))
    first = len(route) - upto
    pts = np.array(
        [G.project_latlon_to_pixel(la, lo, extent, w, h) for la, lo in route[first:]], dtype=np.float64
    )
    pts = np.clip(pts, -3 * w, 4 * w).astype(np.int32)
    cv2.polylines(frame, [pts], False, (255, 255, 255), line_px + 4, cv2.LINE_AA)
    cv2.polylines(frame, [pts], False, line_bgr, line_px, cv2.LINE_AA)
    spots = _pin_spots(engine, extent, stops, (w, h))  # all of them, so a pin doesn't move as the next one lands
    reached = [(s, p) for s, p in zip(stops, spots) if s["at"] >= first]
    _draw_stop_pins(engine, frame, extent, [s for s, _ in reached], pin_shape, [p for _, p in reached])
    img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    return img


def _recap_badges(engine, stops, extent, size, reserved, route_px, card_style: str = "pill", named: bool = False):
    """Every stop's card, laid out by the overview's own layouts with this clip's graphics engine. "pill": the
    recap's slim capsules, no-overlap lattice, no leader lines (_layout_recap_cards), in the order the recap
    would reveal them. "popup": the overview's pop-up cards with straight leaders (_layout_ring_cards).
    `named`: the walk overview's recap cards (bigger, the name inside the photo, the pin's number on the corner).
    [] for a stop set it can't place."""
    from services.mapfetcher.mapgeometry import RouteGeometryProcessor as G

    from services.vdoprocessing.route_inputs import same_place

    w, h = size
    popups, places = [], []
    spots = _pin_spots(engine, extent, stops, size)
    for stop, (pin_x, pin_y) in zip(stops, spots):
        if not stop["photo"]:
            continue
        # One badge per PLACE, as the overview recap (_recap_popup_set): a return stop, or a loop's E back at
        # S, is a second visit to a place already badged. A stop-by is always its own place.
        if not is_stopby_label(stop["badge"]):
            if any(same_place(stop, p) for p in places):
                continue
            places.append(stop)
        x, y = G.project_latlon_to_pixel(stop["lat"], stop["lon"], extent, w, h)
        if not (0 <= x <= w and 0 <= y <= h):
            continue
        popups.append({
            "x": float(x), "y": float(y), "pin_x": pin_x, "pin_y": pin_y, "index": stop["index"], "order": stop["order"],
            "badge_label": stop["badge"], "label": stop["name"],
            "border_color": tuple(reversed(stop["color"])),  # the engine draws in BGR
            "data": {"popup_image": str(stop["photo"]), "arrived": True},
        })
    if not popups:
        return []
    layout = _layout(engine)
    try:
        if card_style == "popup":
            from services.vdoprocessing.spatial_renderer.card_spots import densify

            obstacles = layout.pins.obstacle_points(popups)
            if route_px is not None:
                obstacles = np.vstack([densify(route_px), obstacles])
            engine.cards.name_inside = named
            for popup in popups:
                LeaderStyle.stamp(popup, leader_straight=True)
                if named:
                    CardStyle.stamp(popup, named_card=True,
                                    card_badge=(str(popup["badge_label"]), LeaderStyle.from_popup(popup).border_color))
                    if popup["label"]:
                        CardStyle.stamp(popup, name_w=engine.cards.named_card_width(popup["label"], h))
            cards = layout.ring._layout_ring_cards(
                popups, w, h, reserved_boxes=reserved, route_obstacles=obstacles,
                max_scale=tuning.OVERVIEW_NAMED_CARD_MAX_SCALE if named else tuning.FINALE_POPUP_CARD_SCALE,
                route_line=densify(route_px) if named and route_px is not None else None)
            for card in cards:
                BadgeStyle.clear(card, recap_line_color=True)  # each leader in its pin's color, as the overview's recap
            return cards
        # No leader lines, as every other recap (the badge's number and its dot's colour are the tie): with
        # them the badges were all strung along the top, their lines crossing the whole map.
        return layout.pills._layout_recap_cards(popups, w, h, reserved_boxes=reserved, route_obstacles=route_px,
                                          leaders=False)
    except Exception as exc:  # a layout that can't place them is no reason to lose the clip
        logger.warning("Finale: no recap badges (%s).", exc, exc_info=True)
        return []


def _with_badges(img: Image.Image, engine, badges, alphas, draw_pins: Optional[Callable] = None) -> Image.Image:
    """`img` with each badge drawn at its own alpha, lines first and then the
    capsules — the recap's own order, so no line lands on top of a badge.
    `draw_pins(frame)` redraws the pins between the two, so no line runs over a pin."""
    frame = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
    shown = [(b, a) for b, a in zip(badges, alphas) if a > 0.01]
    for badge, alpha in shown:
        hud = badge.copy()
        CardState.stamp(hud, hud_corner=None)
        LeaderStyle.stamp(hud, draw_leader_line=not CardStyle.from_popup(badge).suppress_leader_line,
                          leader_line_color=(known(BadgeStyle.from_popup(badge).recap_line_color)
                                             or known(LeaderStyle.from_popup(badge).border_color)))
        frame = engine.cards.render_popup_box(frame, hud, alpha=alpha, line_only=True)
    if draw_pins and any(not CardStyle.from_popup(b).suppress_leader_line for b, _ in shown):
        draw_pins(frame)
    for badge, alpha in shown:
        hud = badge.copy()
        CardState.stamp(hud, hud_corner=None)
        LeaderStyle.stamp(hud, draw_leader_line=False)
        CardStyle.stamp(hud, spot_label=bool(known(CardStyle.from_popup(hud).named_card)))
        frame = engine.cards.render_popup_box(frame, hud, alpha=alpha, skip_line=True)
    return Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))


def finale_voice(project_config: dict, project_dir: Path) -> Optional[Tuple[Path, float]]:
    """(wav, seconds) of the finale narration when the project has one and its voice was made for these words."""
    from .audio_step import FINALE_NARRATION_FILENAME, finale_script
    from .helpers import project_audio_dir

    script = finale_script(project_config)
    wav = Path(project_audio_dir(project_dir)) / FINALE_NARRATION_FILENAME
    if not script or not wav.exists():
        return None
    try:
        from services.tts.ttsengine import FFmpegManager

        # Not soundfile: only the TTS servers' own venvs have it, and its ImportError silenced the finale.
        return wav, float(FFmpegManager.get_media_duration(str(wav)))
    except Exception as exc:
        logger.warning("Finale: the narration can't be read, so the finale is silent (%s).", exc)
        return None


def _graphics(settings: dict):
    """The engine this clip draws its badges and summary card with, set up
    the way the overview sets its own up so both look the same."""
    from services.mapfetcher.graphicengine import GraphicsEngine

    return GraphicsEngine(
        summary_card_style=settings.get("summary_card_style", tuning.DEFAULT_SUMMARY_CARD_STYLE),
        summary_card_labels=settings.get("summary_card_labels"),
        theme=tuning.resolve_ui_theme(settings),
    )


def _summary_card(engine, config_path: Path):
    """render(fraction) -> BGRA summary card for the whole route, the one the
    overview ends on. `fraction` (0-1) scales the distance and the times, so
    the finale can tick them up to the real figures. None without a brief."""
    try:
        from services.localization.overview_script import course_summary
        from services.localization.route_brief import load_brief

        summary = course_summary(load_brief(str(config_path)))

        def render(fraction: float = 1.0):
            k = min(max(fraction, 0.0), 1.0)
            return engine.summary.render_summary_card(
                distance_km=summary["total_distance_km"] * k,
                duration_seconds=summary["total_duration_seconds"] * k,
                mode_breakdown={m: v * k for m, v in (summary["mode_breakdown"] or {}).items()},
                mode_duration={m: v * k for m, v in (summary["mode_duration"] or {}).items()},
            )

        return render
    except Exception as exc:
        logger.warning("Finale: no summary card (%s).", exc, exc_info=True)
        return None


def _route_modes(legs: list, cum: np.ndarray) -> List[str]:
    """Each path point's travel mode, by where the brief's legs fall along the route's length."""
    km = np.cumsum([float(leg.get("km") or 0.0) for leg in legs])
    at = np.searchsorted(km, cum / max(float(cum[-1]), 1e-6) * km[-1])
    return [legs[min(int(i), len(legs) - 1)].get("mode") or "walking" for i in at]


def _overview_style(settings: dict) -> str:
    return settings.get("overview_style") or tuning.DEFAULT_OVERVIEW_STYLE


def _walk_look(settings: dict) -> bool:
    return _overview_style(settings) == "walk"


def _named_cards(settings: dict) -> bool:
    """The overview's cards carry their name inside the photo (as WalkOverview._ov_layout_stay_cards decides)."""
    board = storyboard.of(_overview_style(settings))
    return board.cards_stay and not board.stop_card_spotlight


def _overview_hud(settings: dict, config_path: Path, project_dir: Path, engine, route_px, stops, extent, size):
    """The overview recap's themed furniture (title, totals, travel modes, route strip) on this clip's view, or
    None (storyboard hud "summary", no hud.json, or it can't be drawn): the plain summary card is used then."""
    if storyboard.finale(settings).hud != "overview":
        return None
    try:
        from services.localization.overview_script import course_summary
        from services.localization.route_brief import load_brief
        from services.mapfetcher.mapgeometry import RouteGeometryProcessor as G
        from services.vdoprocessing.route_inputs import same_place
        from services.vdoprocessing.spatial_renderer import course_themed
        from services.vdoprocessing.spatial_renderer.card_spots import densify
        from services.vdoprocessing.spatial_renderer.course_timing import stop_distances

        from .animator_config import _hud_config

        hud = _hud_config(JobConfigManager(config_path), project_dir, settings).get("hud")
        if not hud:
            return None
        hud = {**hud, "banners_on": "ending"}
        if _walk_look(settings):  # as the walk overview's recap (WalkOverview._ov_walk_theme)
            hud = {**hud, "title_as_totals": True, "layout": {
                "title": {"scale": 1.21}, "totals": {"anchor": "bottom-right", "scale": 1.21},
                "modes": {"anchor": "top-right"}, **(hud.get("layout") or {})}}
        brief = load_brief(str(config_path))
        path = densify(route_px)
        cum = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(path, axis=0).T))])
        walked = [s for s in stops if not is_stopby_label(s["badge"]) and s["badge"] != "×"]
        places = [G.project_latlon_to_pixel(s["lat"], s["lon"], extent, *size) for s in walked]
        distances = stop_distances(path, cum, places)
        distances[0] = 0.0
        if walked[-1]["badge"] == "E":
            distances[-1] = float(cum[-1])
        named: list = []
        for distance, stop in zip(distances, walked):
            if stop["name"] and (not named or distance > named[-1][0]):
                named.append((distance, stop["badge"], stop["name"]))
        return course_themed.themed_panels(
            engine, hud, size[0], size[1], course_summary(brief), named, cum, _route_modes(brief["legs"], cum),
            same_place(walked[0], walked[-1]), False, False,
        )
    except Exception as exc:
        logger.warning("Finale: no overview HUD (%s) - using the summary card.", exc, exc_info=True)
        return None


def _photo_path(photo, project_dir: Path) -> Path:
    """A stop's photo as a path: absolute as given, else under the project."""
    return Path(photo) if photo and Path(photo).is_absolute() else project_dir / str(photo or "")


def _last_stop_photo(last: dict, project_dir: Path):
    """(lat, lon, photo path) of the last stop, or None (logged) when it has no photo or position."""
    from services.vdoprocessing.outrocard import _first_image

    photo = _first_image(last)
    photo_path = _photo_path(photo, project_dir)
    lat, lon = last.get("lat"), last.get("lng", last.get("lon"))
    if lat is None or lon is None or not photo or not photo_path.exists():
        logger.info("Finale: the last stop has no photo or position - skipping.")
        return None
    return lat, lon, photo_path


def _finale_badges(waypoints: list, settings: dict) -> list:
    """(glyph, waypoint) of what the finale marks, in route order: the route's stops (S, 1, 2 … E), and every
    stop-by ("+N") and closed place ("×") only as the storyboard asks."""
    from services.vdoprocessing.outrocard import _route_badges
    from services.vdoprocessing.route_inputs import stopby_labels

    board = storyboard.finale(settings)
    on_route = {id(wp): badge for badge, wp in _route_badges(waypoints)}
    labels = stopby_labels(waypoints)
    out = []
    for pos, wp in enumerate(waypoints):
        badge = on_route.get(id(wp)) or ("×" if wp.get("inaccessible") else labels.get(pos, "・"))
        if badge == "×":
            wanted = board.include_closed_waypoint
        else:
            wanted = board.include_stopby_waypoint or not is_stopby_label(badge)
        if wanted:
            out.append((badge, wp))
    return out


def _finale_stops(badges, route, project_dir: Path, settings: dict) -> list:
    """Each stop as the recap knows it: where it is, the colour its dot takes, the glyph and photo its badge
    shows, and the point along the track the drawing route reaches it at (so its dot lands then)."""
    from services.vdoprocessing.outrocard import _first_image

    stops, order = [], 0
    for index, (badge, wp) in enumerate(badges):
        if wp.get("lat") is None:
            continue
        wp_lat, wp_lon = wp["lat"], wp.get("lng", wp.get("lon"))
        if badge.isdigit():
            order = int(badge)
        wp_photo = _first_image(wp)
        wp_photo_path = _photo_path(wp_photo, project_dir)
        # The end is the track's last point: on a loop the nearest one is the start, hiding its pin until then.
        at = len(route) - 1 if badge == "E" else min(
            range(len(route)),
            key=lambda i: (route[i][0] - wp_lat) ** 2 + (route[i][1] - wp_lon) ** 2,
        )
        stops.append({
            "badge": badge, "index": index, "order": order,
            "lat": wp_lat, "lon": wp_lon, "at": at,
            "name": wp.get("label") or wp.get("name") or "",
            "color": _stop_colors(badge, settings),
            "photo": wp_photo_path if wp_photo and wp_photo_path.exists() else None,
        })
    return stops


# The voice starts with the clip's first frame.
_VOICE_START_SECONDS = 0.0


def _hold_seconds(voice) -> float:
    """The whole-route hold, stretched so the voice ends inside the clip."""
    before_hold = tuning.FINALE_PHOTO_SECONDS + tuning.FINALE_ZOOM_SECONDS
    hold_seconds = tuning.FINALE_HOLD_SECONDS
    if voice:
        hold_seconds = max(
            hold_seconds, _VOICE_START_SECONDS + voice[1] + tuning.FINALE_VOICE_TAIL_SECONDS - before_hold
        )
    return hold_seconds


def _leg_end(video_dir: Path) -> Optional[Tuple[dict, Path]]:
    """(end view, clip) of the walk's last leg, when it saved the flat camera and the photo card it ends on."""
    from services.vdoprocessing.route2vdo import leg_clips

    route_dir = Path(video_dir) / "route"
    numbers = [m.group(1) for p in route_dir.glob("02_waypoint_*.mp4") if (m := re.match(r"02_waypoint_(\d+)_", p.name))]
    if not numbers:
        return None
    prefix = f"02_waypoint_{max(numbers, key=int)}_"
    clips = leg_clips(route_dir, f"{prefix}*.mp4")
    try:
        view = json.loads((route_dir / f"{prefix}endview.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not clips or view.get("pitch") or not view.get("card"):
        return None
    return view, clips[-1]


def _last_frame(clip: Path, size) -> Optional[Image.Image]:
    from services.vdoprocessing.video_frames import clip_end_frames

    with tempfile.TemporaryDirectory(prefix="navivi_finale_") as tmp:
        ends = clip_end_frames(str(clip), tmp)
        if not ends:
            return None
        with Image.open(ends[1]) as frame:
            return frame.convert("RGB").resize(size, Image.LANCZOS)


def _clip_key(
    project_dir: Path, settings: dict, size, voice, stops: list, photo_path: Path, shrink: bool = True, leg_end=None,
) -> str:
    from . import clip_cache

    return clip_cache.fingerprint(
        {
            "settings": settings, "size": size, "voice": voice and voice[1], "shrink": shrink,
            "leg_end": leg_end and leg_end[0],
            "hud": layout.fingerprint(project_dir),
            "stops": [
                (s["badge"], s["lat"], s["lon"], s["name"], str(s["photo"] or "")) for s in stops
            ],
        },
        [
            gps_data_dir(project_dir) / "gpsdata.csv", photo_path, voice and voice[0], leg_end and leg_end[1],
            __file__, tuning.__file__, storyboard._DIR / "finale.json",
            # the card layouts the finale borrows
            Path(__file__).parents[1] / "spatial_renderer" / "card_layout.py",
            Path(__file__).parents[1] / "spatial_renderer" / "layout_geometry.py",
            Path(__file__).parents[1] / "spatial_renderer" / "layout_spaces.py",
            Path(__file__).parents[1] / "spatial_renderer" / "pill_lattice.py",
            Path(__file__).parents[1] / "spatial_renderer" / "pill_slots.py",
            Path(__file__).parents[1] / "spatial_renderer" / "ring_layout.py",
            Path(__file__).parents[1] / "spatial_renderer" / "card_spots.py",
            Path(__file__).parents[1] / "spatial_renderer" / "course_themed.py",
        ],
    )


def _pull_back_maps(
    settings: dict, route, stops: list, size, fps: int, lat, lon, room_for_hud: bool = False, start_view=None,
) -> tuple:
    """(frames, maps): the pydeck pull-back, close-up first, and each frame overlaid with the route and stops.
    `start_view` (lon, lat, zoom): the walk's last camera, which it then starts on, in the walk's map style."""
    lats, lons = [p[0] for p in route], [p[1] for p in route]
    pad_lat, pad_lon = (max(lats) - min(lats)) * 0.12 + 1e-4, (max(lons) - min(lons)) * 0.12 + 1e-4
    bbox = {"min_lat": min(lats) - pad_lat, "max_lat": max(lats) + pad_lat, "min_lon": min(lons) - pad_lon, "max_lon": max(lons) + pad_lon}
    if room_for_hud:  # the route between the title and totals above and the strip below, as the overview frames it
        from .overview_framing import _reserve_overview_bands, _widen

        top, zoom_out = tuning.OVERVIEW_TOP_BAND_FRACTION, 1.0
        if _walk_look(settings):
            top, zoom_out = tuning.WALK_THEMED_TOP_BAND_FRACTION, tuning.WALK_THEMED_ZOOM_OUT
        bbox = _widen(_reserve_overview_bands(
            bbox, size, size[1] * top, size[1] * tuning.OVERVIEW_BOTTOM_BAND_FRACTION), zoom_out)
    from services.mapbox_token import resolve_mapbox_token
    from services.mapfetcher.maplanguage import resolve_map_style
    from services.mapfetcher.pydeck_overview import capture_pydeck_zoom_sequence

    n = max(2, int(tuning.FINALE_ZOOM_SECONDS * fps))
    frames = capture_pydeck_zoom_sequence(
        bbox, size, float(lat), float(lon), n, zoom_boost=tuning.FINALE_ZOOM_BOOST,
        mapbox_key=resolve_mapbox_token(settings),
        map_style=resolve_map_style(settings, "mapbox/outdoors-v12" if start_view else "mapbox/streets-v12"),
        route_latlon=route, end_view=start_view,
    )[::-1]  # pulls back: the close-up first
    # [NOTE] The overview's own route colour, read the way render_look reads it (the app writes RGB), not the
    # way outrocard does, which hands back the project's cyan as orange.
    from .render_look import _project_color

    line_bgr = _project_color(settings, "line_color", tuning.MODE_LINE_COLORS["walking"])
    line_px = int(settings.get("line_thickness") or 6)
    engine = _graphics(settings)
    pin_shape = storyboard.finale(settings).pin_shape
    # The route traces itself over the first part of the pull-back, then stays whole for the rest of it.
    maps = [
        _map_frame(
            engine, f, ext, route, stops, line_bgr, line_px,
            drawn=_ease((i + 1) / max(1, len(frames) * _ROUTE_DRAW_FRACTION)), pin_shape=pin_shape,
        )
        for i, (f, ext) in enumerate(frames)
    ]
    return frames, maps


_SUMMARY_MARGIN = 20


def _summary_box(card_render, out_w: int, out_h: int) -> list:
    """The summary card's corner, reserved from the badge layout; [] without a card."""
    if card_render is None:
        return []
    sample = card_render(1.0)
    return [(
        out_w - sample.shape[1] - _SUMMARY_MARGIN, out_h - sample.shape[0] - _SUMMARY_MARGIN,
        float(out_w - _SUMMARY_MARGIN), float(out_h - _SUMMARY_MARGIN),
    )]


class _Scene(NamedTuple):
    """What the finale's frames are drawn from."""
    fps: int
    size: Tuple[int, int]
    full: Image.Image  # the last stop's photo, fitted to the frame
    engine: object
    card_render: Optional[Callable]
    maps: list
    frames: list
    lat: float
    lon: float
    badges: list
    hold_seconds: float
    card_w: int
    card_h: int
    shrink: bool = True  # opens fullscreen and shrinks onto the pin; else the card starts on the pin
    draw_pins: Optional[Callable] = None  # redraws the pins over the cards' leader lines
    hud: Optional[object] = None  # the overview's themed furniture, in place of the summary card
    handoff: Optional[Image.Image] = None  # the walk's last frame, held and faded into the first map
    card_offset: Optional[Tuple[float, float]] = None  # (left, top) of the walk's card from the pin


def _shrinks(settings: dict, end_stop: dict) -> bool:
    """The fullscreen photo follows the end stop's attraction clip. A stop without narration only had its pop-up
    card, so the finale carries on from that, unless the storyboard's shrink_without_voice says to shrink anyway."""
    from .audio_step import no_narration_stop

    return storyboard.finale(settings).shrink_without_voice or not no_narration_stop(end_stop)


def _build_scene(
    settings: dict, config_path: Path, photo_path: Path, route, stops: list, frames: list, maps: list,
    size, fps: int, lat, lon, hold_seconds: float,
) -> _Scene:
    """Loads the photo and the graphics, and lays every stop's card out on the view the pull-back ends on
    exactly as the overview lays them out."""
    from services.mapfetcher.mapgeometry import RouteGeometryProcessor as G

    out_w, out_h = size
    full = ImageOps.fit(Image.open(photo_path).convert("RGB"), size, Image.LANCZOS)
    engine = _graphics(settings)
    card_w = int(out_w * 0.2)
    card_h = int(card_w * out_h / out_w)
    final_extent = frames[-1][1]
    route_px = np.array(
        [G.project_latlon_to_pixel(la, lo, final_extent, out_w, out_h) for la, lo in route],
        dtype=float,
    )
    project_dir = Path(JobConfigManager(config_path).get("directory_path") or config_path.parent)
    hud = _overview_hud(settings, config_path, project_dir, engine, route_px, stops, final_extent, size)
    card_render = None if hud else _summary_card(engine, config_path)
    reserved = hud.reserved if hud else _summary_box(card_render, out_w, out_h)
    recap_badges = _recap_badges(engine, stops, final_extent, size, reserved, route_px,
                                 card_style=storyboard.finale(settings).card_style, named=_named_cards(settings))
    draw_pins = partial(_draw_stop_pins, engine, extent=final_extent, stops=stops,
                        pin_shape=storyboard.finale(settings).pin_shape)
    # Revealed first stop first, in walking order (the user's choice), though the route unspools backwards.
    recap_badges.sort(key=lambda b: int(b.get("index", 0)))
    return _Scene(fps, size, full, engine, card_render, maps, frames, lat, lon, recap_badges, hold_seconds, card_w,
                  card_h, draw_pins=draw_pins, hud=hud)


def _card_box(scene: _Scene, i: int) -> Tuple[float, float, float, float]:
    """(left, top, pin x, pin y) of the photo card on pull-back frame `i`."""
    from services.mapfetcher.mapgeometry import RouteGeometryProcessor as G

    out_w, out_h = scene.size
    px, py = G.project_latlon_to_pixel(float(scene.lat), float(scene.lon), scene.frames[i][1], out_w, out_h)
    dx, dy = scene.card_offset or (-scene.card_w / 2, -scene.card_h - 40)
    left = min(max(px + dx, 16), out_w - scene.card_w - 16)
    top = min(max(py + dy, 16), out_h - scene.card_h - 16)
    return left, top, px, py


def _with_card(scene: _Scene, base: Image.Image, box, scale: float, alpha: float, leader: float, pin) -> Image.Image:
    img = base.copy()
    left, top, w, h = box
    if leader > 0 and pin:
        d = ImageDraw.Draw(img, "RGBA")
        d.line([(left + w / 2, top + h), (pin[0], pin[1] - 4)], fill=(255, 255, 255, int(255 * leader)), width=3)
    if alpha > 0:
        cw, ch = max(1, int(w * scale)), max(1, int(h * scale))
        photo_img = ImageOps.fit(scene.full, (cw, ch), Image.LANCZOS)  # cropped, not squashed, into another shape
        mask = Image.new("L", (cw, ch), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, cw - 1, ch - 1], radius=int(14 * (1 - min(1.0, w / scene.size[0]))) + 2, fill=int(255 * alpha))
        img.paste(photo_img, (int(left + (w - cw) / 2), int(top + (h - ch) / 2)), mask)
    return img


def _pull_back_frames(scene: _Scene):
    """Opens on the held fullscreen photo, which the pull-back then shrinks back onto its pin and fades off it
    (without `scene.shrink`, it holds the map with the card already on its pin, then pulls back; with
    `scene.handoff` it holds that picture instead and fades it into the map)."""
    out_w, out_h = scene.size
    shrink = max(1, int(len(scene.maps) * 0.35))
    fade = max(1, int(len(scene.maps) * 0.3))

    def frame(i: int):
        left, top, px, py = _card_box(scene, i)
        t = _ease(min(1.0, i / shrink)) if scene.shrink else 1.0
        box = tuple(
            a + (b - a) * t
            for a, b in zip((0.0, 0.0, float(out_w), float(out_h)), (left, top, float(scene.card_w), float(scene.card_h)))
        )
        f = min(1.0, max(0.0, (i - shrink) / fade))
        return np.asarray(_with_card(scene, scene.maps[i], box, 1 - 0.4 * f, 1 - f, (1 - f) * t, (px, py)))

    handoff = None if scene.shrink else scene.handoff
    still = scene.full if scene.shrink else handoff
    opening = frame(0) if still is None else np.asarray(still)
    for _ in range(int(tuning.FINALE_PHOTO_SECONDS * scene.fps)):
        yield opening
    if handoff is not None:
        first, fading = frame(0), int(tuning.FINALE_HANDOFF_SECONDS * scene.fps)
        for k in range(1, fading + 1):
            yield cv2.addWeighted(first, k / (fading + 1), opening, 1 - k / (fading + 1), 0)
    yield from (frame(i) for i in range(len(scene.maps)))


def _hold_frames(scene: _Scene):
    """The whole route in shot: each stop's badge arrives in turn, the summary card fades in and its distance
    and time tick up to the real figures, and the finished picture (the recap's) is held."""
    fps, badges, card_render = scene.fps, scene.badges, scene.card_render
    step = max(1, int(_BADGE_STEP_SECONDS * fps))
    badge_fade = max(1, int(_BADGE_FADE_SECONDS * fps))
    count_frames = max(1, int(_COUNT_UP_SECONDS * fps))
    card_fade = max(1, int(0.4 * fps))
    settled = None
    for i in range(int(scene.hold_seconds * fps)):
        alphas = [min(1.0, max(0.0, (i - j * step) / badge_fade)) for j in range(len(badges))]
        done = all(a >= 1.0 for a in alphas)
        if done and settled is not None:
            yield settled
            continue
        img = scene.maps[-1]
        if badges:
            img = _with_badges(img, scene.engine, badges, alphas, scene.draw_pins)
        if card_render is None:
            frame_rgb = np.asarray(img)
        else:
            counted = card_render(min(1.0, (i + 1) / count_frames))
            frame = scene.engine.summary.composite_card_on_frame(
                cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR),
                counted, alpha=min(1.0, (i + 1) / card_fade),
            )
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        if scene.hud:
            frame = cv2.cvtColor(frame_rgb, cv2.COLOR_RGB2BGR)
            for card in scene.hud.finished():
                card.paste(frame, alpha=min(1.0, (i + 1) / card_fade))
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        if done and i + 1 >= count_frames:
            settled = frame_rgb  # nothing moves after this; reuse it
        yield frame_rgb


def _finale_frames(scene: _Scene):
    yield from _pull_back_frames(scene)
    yield from _hold_frames(scene)


def render_finale_clip(project_config_path: str, force: bool = False) -> Optional[str]:
    """98_finale.mp4, or None (never raises) when it is switched off, there is no track or photo, or it fails."""
    config_path = Path(project_config_path)
    try:
        job_config = JobConfigManager(config_path)
        settings = job_config.get("settings", {}) or {}
        if not settings.get("enable_finale", tuning.DEFAULT_ENABLE_FINALE) or not settings.get("enable_outro", tuning.DEFAULT_ENABLE_OUTRO):
            return None
        project_dir = Path(job_config.get("directory_path") or config_path.parent)
        from services.vdoprocessing.outrocard import _pipe_frames, _route_badges
        from . import clip_cache
        from .outro_step import _route_frame_size

        waypoints = job_config.get("waypoints", []) or []
        badges = _route_badges(waypoints)
        route = route_latlon(project_dir)
        if len(badges) < 2 or len(route) < 2:
            logger.info("Finale: no route track or stops yet - skipping.")
            return None
        last = _last_stop_photo(badges[-1][1], project_dir)
        if last is None:
            return None
        lat, lon, photo_path = last
        stops = _finale_stops(_finale_badges(waypoints, settings), route, project_dir, settings)

        video_dir = project_video_dir(project_dir)
        size = _route_frame_size(Path(video_dir)) or (1920, 1080)
        fps = int(settings.get("fps") or tuning.INTRO_FPS)
        voice = finale_voice({"settings": settings}, project_dir)
        shrink = _shrinks(settings, badges[-1][1])
        hold_seconds = _hold_seconds(voice)
        leg_end = None if shrink else _leg_end(Path(video_dir))

        out = Path(video_dir) / tuning.FINALE_OUTPUT_FILENAME
        key = _clip_key(project_dir, settings, size, voice, stops, photo_path, shrink, leg_end)
        if not force and clip_cache.reusable(project_dir, out, key):
            return str(out)

        room_for_hud = storyboard.finale(settings).hud == "overview" and layout.read(project_dir) is not None
        handoff = leg_end and _last_frame(leg_end[1], size)
        if not shrink and handoff is None:
            logger.info("Finale: the last leg saved no end view, so it can't open on its last frame. "
                        "Delete that leg's clip and render again.")
        start_view = tuple(leg_end[0][k] for k in ("lon", "lat", "zoom")) if handoff else None
        frames, maps = _pull_back_maps(settings, route, stops, size, fps, lat, lon, room_for_hud, start_view)
        scene = _build_scene(
            settings, config_path, photo_path, route, stops, frames, maps, size, fps, lat, lon, hold_seconds
        )
        scene = scene._replace(shrink=shrink)
        if handoff:
            from services.mapfetcher.mapgeometry import RouteGeometryProcessor as G

            left, top, w, h = leg_end[0]["card"]["box"]
            px, py = G.project_latlon_to_pixel(float(lat), float(lon), frames[0][1], *size)
            scene = scene._replace(handoff=handoff, card_w=int(w), card_h=int(h), card_offset=(left - px, top - py))
        part = out.with_name(out.stem + ".part.mp4")
        if not _pipe_frames(_finale_frames(scene), part, fps, size):
            return None
        part.replace(out)
        from services.vdoprocessing.cliptiming import timing_sidecar_path, write_audio_offset

        if voice:
            write_audio_offset(str(out), _VOICE_START_SECONDS)  # the timeline plays the narration from here
        else:
            Path(timing_sidecar_path(str(out))).unlink(missing_ok=True)
        clip_cache.remember(project_dir, out, key)
        logger.info("Finale clip generated: %s", out)
        return str(out)
    except Exception:
        logger.warning("Finale clip failed - the outro follows the last stop directly.", exc_info=True)
        return None
