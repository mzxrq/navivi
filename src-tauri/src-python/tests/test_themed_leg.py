"""The walking leg's themed HUD: what each card says, which pictures are drawn and when they change."""

from pathlib import Path
import pytest

from services import video_text
from services.vdoprocessing.pydeckrecorder.themed_leg import CARDS, ThemedLegHud

# (text, badge, is stop-by), as the leg's banner lists them
BANNER = [("加太駅", "S", False), ("番所", None, True), ("加太港", "2", False)]


def _hud(layout=None, **more):
    return ThemedLegHud({"layout": layout or {}, "fingerprint": "abc"}, "sea", "walking", (2.0, 1800), (8.0, 7200),
                        **more)


def test_stop_bys_wear_the_number_their_map_pin_shows():
    places = _hud(stopby_glyphs=["+3"]).places_of(BANNER, "加太港", ("S", "2"), {"番所"})

    assert [(p.name, p.glyph, p.off_route) for p in places] == [
        ("加太駅", "S", False), ("番所", "+3", True), ("加太港", "2", False)]


def test_a_leg_with_no_chain_shows_its_destination():
    assert _hud().places_of([], "加太港", (None, "2"), set())[0][:2] == ("加太港", "2")


def test_a_legs_stop_by_numbers_come_from_the_map_not_from_counting():
    from types import SimpleNamespace

    from services.vdoprocessing.route2vdo import RouteAnimator

    # An earlier leg's stop-bys are not counted: stop-bys +4 (a return to an earlier one) and an unnumbered one.
    leg = {"labels": ["加太駅", "番所", None, "寄り道", "加太港"], "stopbys": [False, True, True, True, True],
           "stopby_labels": [None, "+4", "+8", None, "+9"], "mode": "walking"}
    animator = SimpleNamespace(config={"hud": {"theme": "sea", "layout": {}}})
    ctx = SimpleNamespace(leg_totals=[(1.0, 60), (2.0, 120)], wp_by_id={})

    hud = RouteAnimator._themed_leg_hud(animator, ctx, 1, "walking", [{"mode": "walking"}, leg])

    # In banner order; the destination is the banner's last place (its own pin glyph), not one of these.
    assert hud.stopby_glyphs == ["+4", "・"]


def test_the_figures_left_are_drawn_in_coarse_steps():
    hud = _hud()
    hud.places, hud.labels = hud.places_of(BANNER, "加太港", ("S", "2"), set()), video_text.labels_for("ja")

    card = lambda share: hud._card("remaining", share, 0.0, (0, 1)).html

    assert card(0.500) == card(0.504)  # each new figure card costs render time


def _figures(leg, after, shares):
    """Per share: the remaining card's font sizes and where its units stand, as drawn."""
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    from services.hudtheme import render

    hud = ThemedLegHud({"layout": {}}, "sea", "walking", leg, after)
    hud.places, hud.labels = hud.places_of(BANNER, "加太港", ("S", "2"), set()), video_text.labels_for("ja")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--disable-gpu"])
        page = render._new_page(browser, 1.0)
        found = []
        for share in shares:
            page.evaluate("html => { document.body.innerHTML = html; }", hud._card("remaining", share, 0.0, (0, 1)).html)
            page.evaluate(render._FIT_JS)
            found.append(page.evaluate("""() => {
                const shown = [...document.querySelectorAll('.num')].filter(n => n.checkVisibility({visibilityProperty: true}));
                return { sizes: shown.map(n => getComputedStyle(n).fontSize),
                         units: shown.flatMap(n => [...n.querySelectorAll('.u')].map(u => u.getBoundingClientRect().x)) };
            }"""))
        browser.close()
    return found


def test_only_the_digits_move_as_the_figures_left_count_down():
    # 12.8 km 2h18 down to 11.1 km 2h05: as many digits all the way.
    found = _figures((1.7, 780), (11.1, 7500), [i / 12 for i in range(13)])

    assert all(f == found[0] for f in found), found


def test_the_figures_keep_their_size_when_they_lose_a_digit():
    found = _figures((3.0, 3000), (8.0, 1500), [0.0, 0.5, 1.0])  # 11.0 km 1h15 down to 8.0 km 25 min

    assert len({size for f in found for size in f["sizes"]}) == 1, found


def test_one_traveller_slides_along_a_bar_drawn_once(monkeypatch):
    monkeypatch.setattr(video_text, "current_labels", lambda: video_text.labels_for("ja"))
    hud = _prepared(_hud(_RAIL_ON))

    at = lambda share: {i[0]: i for i in hud.items(share, 0.0, (0, 1)) if i[0].startswith("leg_rail")}
    first, near, further = at(0.5), at(0.501), at(0.502)

    assert set(first) == {"leg_rail", "leg_rail_walked", "leg_rail_walker"}
    assert set(near) == {"leg_rail_walked", "leg_rail_walker"}  # the bar itself never changes
    step = near["leg_rail_walker"][2] - first["leg_rail_walker"][2]
    assert 0 < step < 1.5 and further["leg_rail_walker"][2] - near["leg_rail_walker"][2] == pytest.approx(step, abs=0.02)
    assert near["leg_rail_walked"][7] == pytest.approx(first["leg_rail_walked"][7] - step, abs=0.02)
    rail_pictures = {card for html, card in hud._pictures.items() if "data-rail" in html}
    assert len(rail_pictures) == 3  # the empty bar, the walked bar, the traveller


def test_a_users_rail_style_without_layers_is_still_drawn_step_by_step(monkeypatch, tmp_path):
    monkeypatch.setattr(video_text, "current_labels", lambda: video_text.labels_for("ja"))
    monkeypatch.setenv("NAVIVI_STYLES_DIR", str(tmp_path))
    (tmp_path / "leg_rail").mkdir()
    (tmp_path / "leg_rail" / "mine.html").write_text(
        '<div class="card" style="width:636px;height:82px">{{ (share * 100)|f1 }}</div>', encoding="utf-8")
    hud = _prepared(_hud({"leg_rail": {"show": True, "style": "mine"}}))

    assert [i[0] for i in hud.items(0.5, 0.0, (0, 1)) if i[0].startswith("leg_rail")] == ["leg_rail"]


_RAIL_ON = {"leg_rail": {"show": True}}  # off by default


def _prepared(hud, frame=(1280, 720)):
    pytest.importorskip("playwright")
    places = hud.places_of(BANNER, "加太港", ("S", "2"), set())
    hud.prepare(frame, places, [(0.5, "+1")], [i / 10 for i in range(11)], [0.0, 91.0, 92.0],
                [(0, 1), (1, 2)])
    return hud


def test_only_the_cards_that_changed_are_swapped(monkeypatch):
    monkeypatch.setattr(video_text, "current_labels", lambda: video_text.labels_for("ja"))
    hud = _prepared(_hud(_RAIL_ON))

    first = hud.items(0.0, 0.0, (0, 1))
    same = hud.items(0.0, 1.0, (0, 1))  # one degree: the same compass picture
    walked = hud.items(0.5, 91.0, (1, 2))

    layers = {"leg_rail_walked", "leg_rail_walker"}
    assert {i[0] for i in first} == set(CARDS) | layers and same == []
    assert {i[0] for i in walked} == {"next", "compass", "remaining"} | layers
    assert hud.items(1.0, 91.0, (1, 2))  # every state asked for during the walk was drawn beforehand
    boxes = {i[0]: (i[2], i[3], i[2] + i[4], i[3] + i[5]) for i in first}
    assert boxes["leg_rail"][2] <= boxes["leg_banner"][0]
    assert all(0 <= x0 and x1 <= 1280 and 0 <= y0 and y1 <= 720 for x0, y0, x1, y1 in boxes.values())


def test_hidden_cards_are_neither_drawn_nor_kept_clear_of():
    hud = _hud({"compass": {"show": False}, "leg_rail": {"show": True, "anchor": "top-center"}})

    assert len(hud.room((1280, 720))) == len(CARDS) - 1
    _prepared(hud)
    assert "compass" not in {i[0] for i in hud.items(0.0, 0.0, (0, 1))}
    assert hud.rail_top() is None  # not at the foot: nothing has to sit above it


def test_the_walks_totals_sit_on_top_and_this_legs_figures_below():
    entries = _hud().entries

    assert entries["remaining"].anchor == "top-right" and entries["leg_banner"].anchor == "bottom-right"
    assert entries["compass"].anchor == "top-right" and entries["compass"].y > entries["remaining"].y + 76
    assert not entries["leg_rail"].show


def test_a_themed_leg_renders_again_when_the_figures_on_its_cards_change():
    config = {"layout": {}, "fingerprint": "abc"}
    made = lambda after: ThemedLegHud(config, "sea", "walking", (2.0, 1800), after).fingerprint

    assert made((8.0, 7200)) != made((8.0, 7600))  # a later leg takes longer: this one's time left changes
    assert made((8.0, 7200)) == made((8.0001, 7200.3))


def test_a_ferry_route_renders_again_when_the_ferry_speed_changes(tmp_path, monkeypatch):
    import json

    from services import tuning
    from services.vdoprocessing.videopipeline.render_checkpoint import _checkpoint_parts, _route_changes

    def parts(mode):
        config = tmp_path / "job_config.json"
        config.write_text(json.dumps({"waypoints": [{"routeMode": mode}]}), encoding="utf-8")
        return _checkpoint_parts(str(config), {}, None, None), str(config)

    new, path = parts("ferry")
    monkeypatch.setitem(tuning.REPORTED_MODE_SPEED_KMH, "ferry", 99.0)
    old, _ = parts("ferry")

    assert "route.speeds" in _route_changes(old, "k", "k2", new, path)
    del old["route.speeds"]  # a render from before this was recorded
    assert "route.speeds" in _route_changes(old, "k", "k2", new, path)
    assert "route.speeds" not in parts("walking")[0]


def test_a_themed_look_change_renders_the_route_again():
    from services.vdoprocessing.videopipeline.render_checkpoint import _route_changes

    old = {"route.waypoints": "w", "route.hud": "before"}

    assert "route.hud" in _route_changes(old, "k", "k2", {**old, "route.hud": "after"}, "missing.json")
    assert "route.hud" not in _route_changes(old, "k", "k2", dict(old), "missing.json")


CUSTOM = {"custom1": {"anchor": "top-left", "w": 300, "h": 60, "anim": "slide", "items": [
    {"type": "text", "text": "Kada", "x": 0, "y": 0, "w": 0.5, "h": 1},
    {"type": "counter", "source": "distance_left", "x": 0.5, "y": 0, "w": 0.5, "h": 1}]}}


def _custom_hud(layout=CUSTOM):
    hud = _hud(layout)
    hud.places, hud.labels = hud.places_of(BANNER, "加太港", ("S", "2"), set()), video_text.labels_for("en")
    return hud


def test_a_custom_banner_is_a_card_with_its_items():
    hud = _custom_hud()

    card = hud._card("custom1", 0.0, 0.0, (0, 1))

    assert hud.names == CARDS + ("custom1",)
    assert (card.width, card.height) == (300, 60) and "Kada" in card.html and 'class="u">km' in card.html


def test_no_custom_banner_leaves_the_cards_as_they_were():
    assert _hud().names == CARDS


def test_a_banner_that_comes_in_is_see_through_then_whole():
    hud = _custom_hud()
    card = hud._card("custom1", 0.0, 0.0, (0, 1))
    hud._pictures[card.html] = type("P", (), {"src": "x", "width": 300.0, "height": 60.0})()
    hud._card = lambda name, *a: card if name == "custom1" else None  # only this card, no drawing needed
    hud.frame = (1920, 1080)

    start, end = hud.items(0, 0, (0, 1), 0.0)[0], hud.items(0, 0, (0, 1), 9.0)[0]

    assert start[8] == 0.0 and end[8] == 1.0
    assert start[3] < end[3]  # slides down from above the frame


def test_counters_roll_with_the_share_walked():
    hud = _custom_hud()
    hud.vias = [(0.25, "+1"), (0.75, "+2")]
    hud.heights = [10.0, 30.0]

    start, half, end = hud._counters(0.0), hud._counters(0.5), hud._counters(1.0)

    assert (start["distance_walked"], half["distance_walked"], end["distance_left"]) == ("0 m", "1.0 km", "0 m")
    assert [c["stop_count"] for c in (start, half, end)] == ["0", "1", "2"]
    assert (start["elevation"], half["elevation"], end["elevation"]) == ("10 m", "20 m", "30 m")
    assert start["time_left"] != half["time_left"] != end["time_left"]


def test_the_whole_routes_figures_count_this_leg_down_and_keep_the_later_ones():
    hud = _custom_hud()  # 2 km / 30 min, then 8 km / 2 h

    start, end = hud._counters(0.0), hud._counters(1.0)

    assert (start["route_distance_left"], end["route_distance_left"]) == ("10.0 km", "8.0 km")
    assert end["route_time_left"] == video_text.format_duration(hud.labels, 7200) != start["route_time_left"]


def test_the_travel_mode_tag_wears_its_modes_color_and_is_left_out_without_one():
    from services.hudtheme import cards, layout, model
    theme = model.load_theme("sea")
    entry = layout.merge({"custom1": {"items": [{"type": "text", "source": "mode_name", "x": 0, "y": 0, "w": 1, "h": 1}]}})["custom1"]
    tag = f"background:{theme['mode_colors']['ferry']};color:#fff"

    assert tag in cards.custom_card(theme, entry, {"mode": "ferry"}).html
    assert "background:" + theme["mode_colors"]["walking"] not in cards.custom_card(theme, entry, {}).html


def test_a_banner_low_on_the_frame_clears_the_bottom_whatever_its_anchor():
    low = {"custom1": {**CUSTOM["custom1"], "y": 500}}
    off = {n: {"show": False} for n in CARDS}

    assert _hud({**off, **low}).margins((1920, 1080), 100, 100) == (100, (600 - 500) * 1.8 + 40)


def test_leg_figures_and_stop_names_are_counter_sources():
    hud = _custom_hud()
    from services.vdoprocessing.pydeckrecorder.themed_leg import Place
    hud.places = [Place("A", "3"), Place("B", "E")]
    whole, early = hud._counters(0.5, (0, 1)), hud._counters(0.5, (1, 1))
    assert (whole["next_stop"], whole["prev_stop"]) == ("B", "A")
    assert whole["leg_distance"] == hud._counters(0.0)["leg_distance"] and whole["leg_time"]
    assert "prev_stop" not in early  # one stop in the window: nothing before it


def test_no_heights_no_elevation_and_a_moving_banner_draws_a_picture_per_step():
    hud = _custom_hud()
    assert "elevation" not in hud._counters(0.5)
    a, b = (hud._card("custom1", share, 0.0, (0, 1)).html for share in (0.0, 0.5))
    assert a != b and a == hud._card("custom1", 0.004, 0.0, (0, 1)).html  # coarse steps, as the figures left


def test_with_a_sidecar_custom_banners_are_written_not_drawn(tmp_path):
    import json

    lay = {"custom1": {"anchor": "bottom-left", "x": 400, "w": 600, "h": 70, "anim": "fade",
                       "items": [{"type": "text", "text": "Kada", "x": 0, "y": 0, "w": 1, "h": 1}]}}
    hud = ThemedLegHud({"layout": lay, "fingerprint": "a"}, "sea", "walking", (2.0, 1800), (8.0, 7200),
                       sidecar=tmp_path / "02_waypoint_03_banners.json")
    places = hud.places_of(BANNER, "加太港", ("S", "2"), set())

    hud.prepare((1920, 1080), places, [], [0.0, 1.0], [0.0], [(0, 1)], True)

    found = json.loads((tmp_path / "02_waypoint_03_banners.json").read_text())["banners"]
    assert hud.names == tuple(n for n in CARDS if n != "compass") and "-page" in hud.fingerprint  # not drawn in the leg's picture
    assert not any(hud.entries[n].show for n in CARDS if n != "compass") and hud.room((1920, 1080)) == []  # no built-in card either: the leg is the map and its route
    assert hud.items(0.5, 0.0, (0, 1)) == []
    assert [b["name"] for b in found] == ["custom1", "compass"] and found[1]["by"] == "heading" and found[1]["states"]  # the compass: a picture of its own
    assert found[0]["anim"] == "fade" and (tmp_path / found[0]["states"]["0"]).is_file()
    assert found[0]["x"] > 400  # the artboard's 400 px, scaled to the 1080-high frame, minus the shadow margin only


def test_no_sidecar_leaves_the_leg_as_it_was():
    assert _custom_hud().sidecar is None and "-page" not in _custom_hud().fingerprint


def test_the_walked_share_is_recorded_per_moment_and_written_beside_the_banners(tmp_path):
    import asyncio
    import json

    lay = {"custom1": {"w": 300, "h": 60, "items": [{"type": "counter", "source": "distance_walked", "x": 0, "y": 0, "w": 1, "h": 1}]}}
    side = tmp_path / "02_waypoint_01_banners.json"
    hud = ThemedLegHud({"layout": lay, "fingerprint": "a"}, "sea", "walking", (2.0, 1800), (8.0, 7200), sidecar=side)
    hud.prepare((1920, 1080), hud.places_of(BANNER, "加太港", ("S", "2"), set()), [], [i / 20 for i in range(21)], [0.0], [(0, 1)], True)

    class Page:
        async def evaluate(self, *a):
            pass

    for n, share in enumerate([0.0, 0.25, 0.5]):
        asyncio.run(hud.show(Page(), share, 0.0, (0, 1), n / 10))
        hud.log_frame(n / 10)
    hud.write_trace()

    data = json.loads(side.read_text())
    assert data["trace"] == {"seconds": [0.0, 0.1, 0.2], "share": [0.0, 0.25, 0.5], "heading": [0, 0, 0], "window": [[0, 1]] * 3, "clip_starts": [0.0]}
    assert len(data["banners"][0]["states"]) > 5 and set(data["banners"][0]["states"].values()) <= {p.name for p in tmp_path.glob("*.png")}


def test_a_text_item_can_show_the_stops_name_and_scripts():
    from services.hudtheme import cards, layout

    texts = cards.waypoint_texts({"name": "Kada Port", "arrivingNarration": "We {1} reach  the port.", "attractionNarration": " ", "outroDescription": "A quiet harbor."})
    assert texts == {"place_name": "Kada Port", "route_script": "We reach the port.", "description": "A quiet harbor."}
    items = layout._items("custom1", [{"type": "text", "source": s, "x": 0, "y": 0, "w": 1, "h": 1} for s in (*layout.TEXT_SOURCES, "nope")])
    assert [i["source"] for i in items] == list(layout.TEXT_SOURCES)  # a bad source is dropped


def test_progress_heading_and_the_profile_are_counter_sources_and_the_builtin_components_draw_them(monkeypatch, tmp_path):
    import shutil

    import services.addons as addons

    look = tmp_path / "builtin"  # conftest hides them; the built-in folder plus sea, which is an add-on now
    shutil.copytree(Path(addons.__file__).parent / "builtin", look)
    shutil.copytree(Path(addons.__file__).resolve().parents[4] / "addons" / "sea", look / "sea")
    monkeypatch.setattr(addons, "BUILTIN_DIR", look)
    from services.hudtheme import cards, components, layout, model
    from services.vdoprocessing.pydeckrecorder.themed_leg import Place

    hud = _custom_hud()
    hud.places = [Place("A", "3"), Place("B", "E")]
    hud.heights = [0.0, 10.0, 5.0]
    hud.start_heading = 90
    half = hud._counters(0.5, (0, 1))
    assert (half["progress"], half["heading_degrees"]) == ("50", "90") and half["time_elapsed"] and half["heading"]
    assert half["elevation_points"].startswith("0.000,0.000") and len(half["elevation_points"].split()) == 40
    assert hud._prev_glyph((0, 1)) == "3" and hud._prev_glyph((1, 1)) == ""

    assert {c["id"] for c in components.available()} >= {"compass-dial", "progress-bar", "hud-icon", "elevation-chart"}
    entry = layout.merge({"custom1": {"w": 300, "h": 60, "items": [
        {"type": "component:progress-bar", "x": 0, "y": 0, "w": 1, "h": .3},
        {"type": "component:elevation-chart", "x": 0, "y": .4, "w": 1, "h": .6},
        {"type": "stop_number", "which": "prev", "x": 0, "y": 0, "w": .1, "h": .3}]}})["custom1"]
    html = cards.custom_card(model.load_theme("sea"), entry, {"counters": half, "glyph": "E", "prev_glyph": "3"}).html
    assert "<polyline" in html and "<rect" in html and ">3</div>" in html


BOX = {"type": "text", "text": "a", "x": 0, "y": 0, "w": 1, "h": 1}


def test_a_bad_item_style_key_is_dropped_alone():
    from services.hudtheme import layout

    good = {"size": 1.5, "weight": 700, "color": "#112233", "fill": {"color": "#FFFFFF"}}
    (item,) = layout._items("custom1", [{**BOX, "style": {**good, "shape": {"kind": "nope"}}}])
    assert item["style"] == good
    for bad in (None, "bold", {"size": 9}, {"size": True}, {"size": float("nan")}, {"weight": 400}, {"weight": True},
                {"color": "red"}, {"color": "#fff"}, {"fill": {}}):
        (item,) = layout._items("custom1", [{**BOX, "style": bad}])
        assert "style" not in item


def _styled(item, values=None):
    from services.hudtheme import cards, layout, model

    entry = layout.merge({"custom1": {"w": 306, "h": 106, "items": [item]}})["custom1"]
    return cards.custom_card(model.load_theme("sea"), entry, values or {}).html


def test_a_banner_item_is_drawn_with_its_style():
    html = _styled({**BOX, "style": {"size": 2, "weight": 700, "color": "#112233", "fill": {"color": "#445566"},
                                     "shape": {"kind": "polygon", "points": [[0, 0], [1, 0], [0.5, 1]]}}})

    for part in ("font-size:120px", "font-weight:700", "color:#112233", "background:#445566", "clip-path:polygon("):
        assert part in html


def test_a_filled_stop_number_picks_its_text_color_and_loses_its_ring():
    html = _styled({**BOX, "type": "stop_number", "style": {
        "fill": {"color": "#111111"}, "shape": {"kind": "ellipse"}}}, {"glyph": "3"})

    for part in ("background:#111111;", "color:#FFFFFF", "border:0", "border-radius:0", "clip-path:polygon("):
        assert part in html


def test_an_icon_takes_the_background_but_not_the_text_settings():
    html = _styled({**BOX, "type": "mode_icon", "style": {"size": 2, "weight": 700, "color": "#112233",
                                                        "fill": {"color": "#111111"}}})

    assert "background:#111111;color:#FFFFFF" in html and "#112233" not in html and "font-weight:700" not in html


def test_a_bigger_text_still_shrinks_to_its_box():
    assert "--grow:2" in _styled({**BOX, "style": {"size": 2}})


def test_a_banner_naming_the_stop_left_behind_is_drawn_for_every_stretch_of_the_leg(monkeypatch):
    monkeypatch.setattr(video_text, "current_labels", lambda: video_text.labels_for("ja"))
    lay = {"custom1": {"w": 300, "h": 60, "items": [
        {"type": "stop_number", "which": "prev", "x": 0, "y": 0, "w": 0.2, "h": 1},
        {"type": "counter", "source": "prev_stop", "x": 0.2, "y": 0, "w": 0.8, "h": 1}]}}
    hud = _prepared(_hud(lay))

    assert hud.items(0.5, 0.0, (1, 2))  # past the stop-by: the banner now names it as the stop left behind


def test_a_theme_says_how_much_room_its_own_cards_need(monkeypatch):
    from services.hudtheme import model

    plain = _hud().cards_room((1920, 1080))
    load = model.load_theme
    monkeypatch.setattr(model, "load_theme", lambda *a, **k: {**load(*a, **k), "room": {"next": [100, 50]}})
    x0, y0, x1, y1 = _hud(layout={"next": {"scale": 1}}).cards_room((1920, 1080))[0]

    assert (round(x1 - x0), round(y1 - y0)) == (180, 90)
    assert _hud().cards_room((1920, 1080))[1:] == plain[1:]  # the cards it does not name keep theirs


def test_what_is_left_knows_the_travel_mode(monkeypatch):
    from services.hudtheme import cards

    seen = {}
    monkeypatch.setattr(cards, "totals_card", lambda *a, **k: seen.update(k))
    hud = _hud()
    hud.labels = video_text.labels_for("ja")
    hud._card("remaining", 0.0, 0.0, (0, 1))

    assert seen["mode"] == "walking"


def test_the_circles_and_the_map_pins_share_the_themes_and_the_projects_colors(monkeypatch, tmp_path):
    import json
    import shutil

    from services import addons, tuning
    from services.hudtheme import model
    from services.vdoprocessing.videopipeline.render_look import _leg_pin

    shutil.copytree(addons.BUILTIN_DIR / "light", tmp_path / "violet")
    for name, more in (("addon.json", {"id": "violet"}), ("theme.json", {"pins": {"start": "#8B5CF6", "stopby": "#10B981", "end": "red"}})):
        file = tmp_path / "violet" / name
        file.write_text(json.dumps({**json.loads(file.read_text(encoding="utf-8")), **more}), encoding="utf-8")
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path))
    settings = {"hud": {"theme": "violet"}, "marker_color": [1, 2, 3], "stopby_pin_color": [4, 5, 6]}
    hud = ThemedLegHud({"layout": {}, "pins": model.project_pins(settings)}, "violet", "walking", (1.0, 60), (0.0, 0))

    assert [model.pin_color(hud.theme, g) for g in ("S", "2", "+1")] == ["#8B5CF6", "#010203", "#040506"]
    assert [_leg_pin(g, settings, False)["color"] for g in ("S", "2", "+1")] == [(0xF6, 0x5C, 0x8B), (3, 2, 1), (6, 5, 4)]
    assert _leg_pin("E", settings, False)["color"] == tuple(tuning.END_PIN_COLOR)  # "red" is not a color


def test_the_legs_times_add_up_to_the_projects_total():
    from services.vdoprocessing.route2vdo import _fit_leg_seconds

    flat = [(1.0, 600.0), (1.0, 600.0)]
    legs = [{"start_waypoint_id": "a", "end_waypoint_id": "c"}, {"start_waypoint_id": "c", "end_waypoint_id": "d"}]
    brief = [{"from_id": "a", "to_id": "b", "km": 0.5, "minutes": 5}, {"from_id": "b", "to_id": "c", "km": 0.5, "minutes": 5},
             {"from_id": "c", "to_id": "d", "km": 1.0, "minutes": 30}]

    assert _fit_leg_seconds(flat, legs, brief, 80) == [(1.0, 1200.0), (1.0, 3600.0)]
    assert _fit_leg_seconds(flat, legs, brief[:2], 80) == [(1.0, 2400.0), (1.0, 2400.0)]  # no brief for every leg
    assert _fit_leg_seconds(flat, legs, brief, None) == flat
