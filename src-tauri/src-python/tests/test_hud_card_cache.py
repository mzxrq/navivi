"""render_cards keeps its pictures by content, so a card that did not change needs no browser."""
import os
import shutil
import time

import pytest
from PIL import Image

from services.hudtheme import render
from services.hudtheme.cards import Card
from services.projectfiles import hud_cache_dir


@pytest.fixture
def drawn(monkeypatch):
    """The cards each `_draw` call was asked for; every picture differs."""
    calls = []

    def draw(cards, scale, *_):
        calls.append([c.html for c in cards])
        return [Image.new("RGBA", (40 + len(c.html), 30), (len(calls), i, 7, 90)) for i, c in enumerate(cards)]

    monkeypatch.setattr(render, "_draw", draw)
    monkeypatch.setattr(render, "_swept", False)
    return calls


def card(html, **over):
    return Card(html, 100, 50, **over)


def pixels(pictures):
    return [(p.mode, p.size, p.tobytes()) for p in pictures]


def test_second_call_draws_nothing(drawn):
    first = render.render_cards([card("a"), card("bb")], 1.5)
    again = render.render_cards([card("a"), card("bb")], 1.5)
    assert drawn == [["a", "bb"]]
    assert pixels(again) == pixels(first)


def test_only_new_cards_are_drawn_and_order_is_kept(drawn):
    a = render.render_cards([card("a")], 1)
    b, a2, c = render.render_cards([card("bb"), card("a"), card("ccc")], 1)
    assert drawn == [["a"], ["bb", "ccc"]]
    assert pixels([a2]) == pixels(a)
    assert (b.width, c.width) == (42, 43)


def test_scale_look_and_font_are_part_of_the_key(drawn, tmp_path):
    font = tmp_path / "f.ttf"
    shutil.copy(render.font_path("Bold"), font)
    variants = [(card("a"), 1), (card("a"), 2), (card("a", look_class="look-soft"), 1),
                (card("a", font=str(font)), 1), (card("a", numbers=str(font)), 1)]
    for one, scale in variants:
        render.render_cards([one], scale)
    assert len(drawn) == 5
    for one, scale in variants:
        render.render_cards([one], scale)
    assert len(drawn) == 5
    font.write_bytes(font.read_bytes() + b"x")  # another file under the same name
    render.render_cards([card("a", font=str(font))], 1)
    assert len(drawn) == 6


def test_the_page_font_comes_from_every_card(monkeypatch, tmp_path):
    font = tmp_path / "f.ttf"
    shutil.copy(render.font_path("Bold"), font)
    seen = []
    monkeypatch.setattr(render, "_draw", lambda cards, scale, font, *_: seen.append(font) or [Image.new("RGBA", (9, 9)) for _ in cards])
    themed, plain = card("a", font=str(font)), card("bb")
    render.render_cards([themed, plain], 1)
    render.render_cards([themed, card("new")], 1)  # the font's own card is kept, the page still uses its font
    assert seen == [str(font), str(font)]


def test_a_broken_file_is_drawn_again(drawn):
    first = render.render_cards([card("a")], 1)
    (kept,) = hud_cache_dir().glob("*.png")
    kept.write_bytes(kept.read_bytes()[:-30])
    drawn.clear()
    render.render_cards([card("a")], 1)
    assert drawn == [["a"]]
    assert Image.open(kept).convert("RGBA").size == first[0].size


def test_an_unwritable_cache_still_draws(drawn, monkeypatch):
    def full(*_):
        raise OSError("disk full")

    monkeypatch.setattr(render, "write_atomic", full)
    assert render.render_cards([card("a")], 1)[0].size == (41, 30)


def test_old_pictures_are_removed(drawn):
    render.render_cards([card("a"), card("bb")], 1)
    old, recent = hud_cache_dir().glob("*.png")
    now = time.time()
    os.utime(old, (now - 31 * 86400,) * 2)
    os.utime(recent, (now - 86400,) * 2)
    render._swept = False
    render.render_cards([card("ccc")], 1)
    assert not old.exists() and recent.exists()


def test_a_kept_picture_in_use_does_not_grow_old(drawn):
    render.render_cards([card("a")], 1)
    (kept,) = hud_cache_dir().glob("*.png")
    os.utime(kept, (time.time() - 20 * 86400,) * 2)
    render.render_cards([card("a")], 1)
    assert time.time() - kept.stat().st_mtime < 86400


def test_real_pictures_come_back_the_same():
    one = card("<div class='card' style='position:relative;width:200px;height:60px;background:#3a6'>三段壁</div>", look_class="look-soft")
    assert pixels(render.render_cards([one], 1.5)) == pixels(render.render_cards([one], 1.5)) == pixels(render._draw([one], 1.5, "", "", True))
