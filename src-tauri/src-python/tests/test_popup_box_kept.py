"""A photo card is painted once while it and the map under it stay the same, and always looks freshly painted."""
import cv2
import numpy as np
import pytest

from services.mapfetcher.graphicengine import GraphicsEngine
from services.mapfetcher.graphicengine.cards import _blend_card


@pytest.fixture
def photo(tmp_path):
    path = tmp_path / "p.jpg"
    rng = np.random.default_rng(1)
    cv2.imwrite(str(path), cv2.resize(rng.integers(0, 255, (30, 45, 3), np.uint8), (910, 606)))
    return str(path)


@pytest.fixture
def popup(photo):
    return {"data": {"popup_image": photo}, "label": "三段壁", "x": 900, "y": 500, "beside_box": (600, 300),
            "card_scale": 1.0, "border_color": (10, 200, 30)}


def land(seed=2):
    return cv2.resize(np.random.default_rng(seed).integers(0, 255, (54, 96, 3), np.uint8), (1920, 1080))


def counted(engine):
    painted = []
    body = engine.cards._card_body_canvas
    engine.cards._card_body_canvas = lambda *a: painted.append(1) or body(*a)
    return painted


def fresh(frame, popup, alpha=1.0):
    return GraphicsEngine().cards.render_popup_box(frame, popup, alpha=alpha)


def test_the_same_card_on_the_same_map_is_painted_once(popup):
    engine, frame = GraphicsEngine(), land()
    painted, expected = counted(engine), fresh(frame, popup)
    for _ in range(5):
        assert np.array_equal(engine.cards.render_popup_box(frame, popup), expected)
    assert len(painted) == 1


def test_a_changed_map_under_it_paints_again(popup):
    engine, frame = GraphicsEngine(), land()
    painted = counted(engine)
    engine.cards.render_popup_box(frame, popup)
    frame[310, 590] ^= 128  # in the shadow, left of the card
    assert np.array_equal(engine.cards.render_popup_box(frame, popup), fresh(frame, popup))
    assert len(painted) == 2


def test_a_change_elsewhere_does_not(popup):
    engine, frame = GraphicsEngine(), land()
    painted = counted(engine)
    engine.cards.render_popup_box(frame, popup)
    frame[900, 100] = (1, 2, 3)
    out = engine.cards.render_popup_box(frame, popup)
    assert np.array_equal(out, fresh(frame, popup)) and tuple(out[900, 100]) == (1, 2, 3)
    assert len(painted) == 1


@pytest.mark.parametrize("change", [
    {"spot_label": True, "label": "白良浜"}, {"spot_label": True, "show_label": False}, {"border_color": (200, 10, 30)}, {"beside_box": (620, 300)},
    {"card_scale": 1.3}, {"label_font_scale": 1.6}, {"card_badge": ("3", (40, 90, 200))}, {"spot_label": True},
    {"spot_label": True, "named_card": True, "name_w": 1.5}, {"hud_corner": "tr", "beside_box": None}, {"image_display": "cover"}, {"photo": 1},
], ids=lambda c: "+".join(c))
def test_every_input_paints_again(popup, tmp_path, change):
    engine, frame = GraphicsEngine(), land()
    painted = counted(engine)
    if len(change) == 2 and "spot_label" in change:  # this style shows the name
        popup["spot_label"] = True
    before = engine.cards.render_popup_box(frame, popup)
    changed = {k: v for k, v in {**popup, **change}.items() if v is not None}
    if "image_display" in change:
        changed["data"] = {**popup["data"], "image_display": changed.pop("image_display")}
    if changed.pop("photo", None):
        path = tmp_path / "other.png"
        cv2.imwrite(str(path), land(5)[:606, :910])
        changed["data"] = {"popup_image": str(path)}
    after = engine.cards.render_popup_box(frame, changed)
    assert np.array_equal(after, fresh(frame, changed))
    assert not np.array_equal(after, before)
    assert len(painted) == 2


def test_fading_stays_right(popup):
    engine, frame = GraphicsEngine(), land()
    painted = counted(engine)
    for alpha in (0.3, 0.6, 1.0, 0.3):
        assert np.array_equal(engine.cards.render_popup_box(frame, popup, alpha=alpha), fresh(frame, popup, alpha))
    assert len(painted) == 1


def test_a_card_drawn_over_the_result_does_not_change_what_is_kept(popup):
    engine, frame = GraphicsEngine(), land()
    engine.cards.render_popup_box(frame, popup)[:] = 0
    engine.cards.render_popup_box(frame, popup)[:] = 0
    assert np.array_equal(engine.cards.render_popup_box(frame, popup), fresh(frame, popup))


def test_a_sliding_photo_moves(popup):
    popup["data"]["leg_card_bgr"] = np.full((606, 910, 3), (0, 0, 255), np.uint8)
    kept, plain, frame = GraphicsEngine(), GraphicsEngine(), land()
    seen = set()
    for _ in range(150):
        plain.cards._painted.clear()
        out = kept.cards.render_popup_box(frame, popup)
        assert np.array_equal(out, plain.cards.render_popup_box(frame, popup))
        seen.add(out[300:418, 600:810].tobytes())
    assert len(seen) > 5


def test_keeps_at_most_64_and_the_one_in_use_stays(popup):
    engine, frame = GraphicsEngine(), land()
    painted = counted(engine)
    for i in range(80):
        engine.cards.render_popup_box(frame, {**popup, "beside_box": (300 + i, 300)})
        engine.cards.render_popup_box(frame, popup)
    assert len(engine.cards._painted) == 64
    assert len(painted) == 81


@pytest.mark.parametrize("alpha", [1.0, 0.4])
def test_drawing_in_place_gives_the_same_picture(popup, alpha):
    engine, frame = GraphicsEngine(), land()
    expected = fresh(frame, popup, alpha)
    out = engine.cards.render_popup_box(frame, popup, alpha=alpha, in_place=True)
    assert np.array_equal(out, expected)
    assert (out is frame) == (alpha == 1.0)  # a fading card still needs the frame without it


@pytest.mark.parametrize("alpha", [1.0, 0.37, 0.0, np.float64(0.37)])
def test_blending_a_card_rounds_as_it_always_did(alpha):
    rng = np.random.default_rng(3)
    frame, card = land(), rng.integers(0, 256, (200, 300, 4), np.uint8)
    card[:40, :, 3], card[40:80, :, 3] = 0, 255
    a = (card[:, :, 3].astype(np.float32) / 255.0)[..., None] * float(alpha)
    expected = frame.copy()
    expected[50:250, 70:370] = (card[:, :, :3].astype(np.float32) * a + frame[50:250, 70:370].astype(np.float32) * (1 - a)).astype(np.uint8)
    _blend_card(frame, card, 70, 50, alpha)
    assert np.array_equal(frame, expected)
    _blend_card(frame, card[:0], 70, 50, alpha)
    assert np.array_equal(frame, expected)
