"""The user's own pin picture in the video (pinimage.py and where it is wired)."""

import base64

import cv2
import numpy as np
import pytest

from services.mapfetcher.graphicengine import GraphicsEngine
from services.mapfetcher.graphicengine import pinimage
from services.vdoprocessing.pydeckrecorder import pin_icons
from services.vdoprocessing.spatial_renderer.pins import PinPainter
from services.vdoprocessing.videopipeline.render_look import _leg_pin

RED = (0, 0, 255)  # BGR
GREEN = (0, 200, 0)


def _write_png(path, bgra):
    ok, buf = cv2.imencode(".png", bgra)
    assert ok
    path.write_bytes(buf.tobytes())
    return str(path)


@pytest.fixture
def icon(tmp_path):
    """A 64x64 transparent PNG with a solid red square in the middle."""
    img = np.zeros((64, 64, 4), dtype=np.uint8)
    img[16:48, 16:48] = (*RED, 255)
    return _write_png(tmp_path / "icon.png", img)


@pytest.fixture
def photo(tmp_path):
    """A 100x80 opaque green picture (no transparency at all)."""
    img = np.zeros((80, 100, 4), dtype=np.uint8)
    img[:, :] = (*GREEN, 255)
    return _write_png(tmp_path / "photo.png", img)


def _canvas(w=300, h=300):
    return np.full((h, w, 3), 90, dtype=np.uint8)


def test_marker_for_prefers_the_stops_own_image(icon, photo):
    wp = {"customMarker": icon}
    assert pinimage.marker_for(wp, {"routeMarker": photo}) == icon
    assert pinimage.marker_for({}, {"routeMarker": photo}) == photo


def test_marker_for_builtins_and_missing_files_stay_the_teardrop(icon, tmp_path):
    assert pinimage.marker_for({}, {}) is None
    assert pinimage.marker_for({"customMarker": ""}, {"routeMarker": "/defaults/markers/car.svg"}) is None
    # A stop that picked a preset keeps the teardrop even when the project has an image.
    assert pinimage.marker_for({"customMarker": "/defaults/markers/car.svg"}, {"routeMarker": icon}) is None
    assert pinimage.marker_for({"customMarker": str(tmp_path / "gone.png")}, {"routeMarker": icon}) is None
    assert pinimage.marker_for(None, None) is None


def test_marker_for_resolves_relative_paths_against_the_project(icon, tmp_path):
    assert pinimage.marker_for({"customMarker": "icon.png"}, {}, str(tmp_path)) == icon


def test_transparent_icon_is_trimmed_and_haloed(icon):
    sprite = pinimage.load_pin(icon)
    assert sprite is not None
    h, w = sprite.bgra.shape[:2]
    assert 32 < w < 50 and 32 < h < 50  # the 32px square plus a small halo, not the 64px canvas
    assert tuple(sprite.bgra[h // 2, w // 2, :3]) == RED
    assert sprite.bgra[0, 0, 3] < 255  # the corner of the halo is not solid


def test_opaque_picture_becomes_a_round_photo_pin(photo):
    sprite = pinimage.load_pin(photo).bgra
    s = sprite.shape[0]
    assert sprite.shape[0] == sprite.shape[1]
    assert sprite[s // 2, s // 2, 3] == 255 and tuple(sprite[s // 2, s // 2, :3]) == GREEN
    assert sprite[0, 0, 3] == 0  # the square's corner is cut away


def test_unreadable_file_returns_none_and_is_remembered(tmp_path):
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"not an image at all")
    assert pinimage.load_pin(str(bad)) is None
    assert pinimage.load_pin(str(bad)) is None
    assert pinimage.load_pin(str(tmp_path / "missing.png")) is None
    assert pinimage.load_pin(None) is None


def test_cache_follows_the_file(tmp_path):
    path = tmp_path / "p.png"
    img = np.zeros((20, 20, 4), dtype=np.uint8)
    img[5:15, 5:15] = (*RED, 255)
    _write_png(path, img)
    first = pinimage.load_pin(str(path))
    assert pinimage.load_pin(str(path)) is first
    img[5:15, 5:15] = (*GREEN, 255)
    img = np.pad(img, ((0, 10), (0, 10), (0, 0)))
    _write_png(path, img)
    again = pinimage.load_pin(str(path))
    assert again is not first


def test_deck_icon_is_a_transparent_384x512_canvas_with_the_tip_at_the_bottom(icon):
    deck = pinimage.deck_icon(icon)
    assert (deck["width"], deck["height"], deck["anchorY"]) == (384, 512, 512)
    raw = base64.b64decode(deck["url"].split(",", 1)[1])
    canvas = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
    assert canvas.shape == (512, 384, 4)
    assert canvas[0, 0, 3] == 0
    assert canvas[511 - 3, 192, 3] > 0  # the pin touches the bottom edge, centred
    assert pinimage.deck_icon(None) is None


def test_draw_marker_with_image_puts_the_picture_on_the_tip(icon):
    g = GraphicsEngine()
    frame = _canvas()
    g.draw.draw_marker(frame, 150, 200, number="S", color=(0, 128, 0), image=icon)
    head = frame[200 - int(g.marker_radius * 1.4), 150]
    assert tuple(head) == RED
    plain = _canvas()
    g.draw.draw_marker(plain, 150, 200, number="S", color=(0, 128, 0))
    assert not np.array_equal(frame, plain)
    assert tuple(frame[2, 2]) == (90, 90, 90)  # nothing drawn far from the pin


def test_draw_marker_falls_back_to_the_teardrop(tmp_path):
    g = GraphicsEngine()
    expected = _canvas()
    g.draw.draw_marker(expected, 150, 200, number=3)
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"garbage")
    for image in (None, "", str(bad), str(tmp_path / "gone.png")):
        got = _canvas()
        g.draw.draw_marker(got, 150, 200, number=3, image=image)
        assert np.array_equal(got, expected), image


def test_stopby_dot_ignores_the_image(icon):
    g = GraphicsEngine()
    with_image, without = _canvas(), _canvas()
    g.draw.draw_marker(with_image, 150, 200, number="x", is_circle=True, image=icon)
    g.draw.draw_marker(without, 150, 200, number="x", is_circle=True)
    assert np.array_equal(with_image, without)


def test_image_pin_is_clipped_at_the_frame_edge(icon):
    g = GraphicsEngine()
    frame = _canvas(60, 60)
    g.draw.draw_marker(frame, 2, 5, image=icon)  # tip near a corner; must not raise
    g.draw.draw_marker(frame, 500, 500, image=icon)  # fully outside


def test_draw_pin_passes_the_stops_image():
    seen = {}

    class Graphics:
        def draw_marker(self, frame, px, py, **kw):
            seen.update(kw)

    graphics = Graphics()
    graphics.draw = graphics  # the drawer and the engine in one
    pins = PinPainter(graphics)
    pins.color = lambda wp: None

    wp = {"x": 5, "y": 6, "index": 1, "order": 1, "data": {"pin_image": "/a/b.png"}}
    pins.draw(None, wp, 5)
    assert seen["image"] == "/a/b.png"
    wp["data"] = {}
    pins.draw(None, wp, 5)
    assert seen["image"] is None


def test_pydeck_leg_pin_uses_the_image_and_falls_back(icon, tmp_path):
    fallback = "data:image/svg+xml;fallback"
    pin = {"glyph": "2", "color": (1, 2, 3)}
    assert pin_icons._leg_pin_url(pin, fallback).startswith("data:image/svg+xml")
    with_image = pin_icons._leg_pin_url({**pin, "image": icon}, fallback)
    assert with_image.startswith("data:image/png;base64,")
    broken = pin_icons._leg_pin_url({**pin, "image": str(tmp_path / "gone.png")}, fallback)
    assert broken == pin_icons._leg_pin_url(pin, fallback)
    assert pin_icons._leg_pin_url(None, fallback) == fallback


def test_leg_pin_carries_the_image_but_not_for_a_stopby():
    assert "image" not in _leg_pin("2", {}, arrived=False)
    assert _leg_pin("2", {}, arrived=False, image="/x.png")["image"] == "/x.png"
    assert "image" not in _leg_pin("・", {}, arrived=False, image="/x.png")
    assert "image" not in _leg_pin("+1", {}, arrived=False, image="/x.png")


def test_checkpoint_part_only_exists_with_a_marker(icon, tmp_path):
    assert pinimage.marker_inputs_hash({"settings": {}, "waypoints": [{"label": "a"}]}) is None
    assert pinimage.marker_inputs_hash({"settings": {"routeMarker": "/defaults/markers/car.svg"}}) is None
    cfg = {"settings": {}, "waypoints": [{"customMarker": icon}]}
    first = pinimage.marker_inputs_hash(cfg)
    assert first and first == pinimage.marker_inputs_hash(cfg)
    other = _write_png(tmp_path / "other.png", np.full((8, 8, 4), 255, np.uint8))
    assert pinimage.marker_inputs_hash({"settings": {"routeMarker": other}}) != first


def test_a_pins_number_is_written_in_the_pins_own_color():
    g = GraphicsEngine()
    for color in ((200, 90, 30), (40, 40, 220), (20, 20, 20)):  # blue, red, black (BGR)
        frame = _canvas()
        g.draw.draw_marker(frame, 150, 200, number=8, color=color)
        head = frame[150:200, 125:175].reshape(-1, 3).astype(int)
        # Some ink in the white centre is the pin's color, none is the old near-black #111.
        assert (np.abs(head - np.array(color)).sum(axis=1) < 40).any()
        if color != (20, 20, 20):
            assert not (np.abs(head - 17).sum(axis=1) < 30).any()


def test_sprite_cache_is_bounded_and_keeps_the_recently_used(tmp_path, monkeypatch):
    monkeypatch.setattr(pinimage, "_sprites", {})
    monkeypatch.setattr(pinimage, "SPRITE_CACHE_MAX", 2)
    paths = []
    for name in "abc":
        path = tmp_path / f"{name}.png"
        img = np.zeros((20, 20, 4), dtype=np.uint8)
        img[5:15, 5:15] = (*RED, 255)
        _write_png(path, img)
        paths.append(str(path))
    a, b = pinimage.load_pin(paths[0]), pinimage.load_pin(paths[1])
    assert pinimage.load_pin(paths[0]) is a
    pinimage.load_pin(paths[2])
    assert len(pinimage._sprites) == 2
    assert pinimage.load_pin(paths[0]) is a
    assert pinimage.load_pin(paths[1]) is not b


def test_several_svg_pins_are_drawn_in_one_browser(tmp_path, monkeypatch):
    from playwright import sync_api

    monkeypatch.setattr(pinimage, "_sprites", {})
    img = np.zeros((20, 20, 4), dtype=np.uint8)
    img[5:15, 5:15] = (*RED, 255)
    shot = cv2.imencode(".png", img)[1].tobytes()
    launches = []

    class Page:
        def set_content(self, html): pass
        def wait_for_timeout(self, ms): pass
        def screenshot(self, **kw): return shot
        def close(self): pass

    class Browser:
        def new_page(self, **kw): return Page()
        def close(self): pass

    class Playwright:
        def __enter__(self):
            self.chromium = self
            return self

        def __exit__(self, *exc): pass

        def launch(self, **kw):
            launches.append(1)
            return Browser()

    monkeypatch.setattr(sync_api, "sync_playwright", Playwright)
    paths = []
    for name in "abc":
        path = tmp_path / f"{name}.svg"
        path.write_text("<svg/>")
        paths.append(str(path))

    pinimage.preload_pins([None, *paths, paths[0], str(tmp_path / "gone.svg")])
    assert all(pinimage.load_pin(p) is not None for p in paths)
    assert len(launches) == 1
