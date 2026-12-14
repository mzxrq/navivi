"""What each themed card shows, handed to its style file (styles.py; the built-in ones are in addons/builtin/default-cards/).

Names are the user's own text: the templates escape them. Theme files are ours and go in as they are (Markup).
"""

from __future__ import annotations

import math
import string
from typing import Dict, NamedTuple, Optional, Sequence, Tuple

from markupsafe import Markup

from services import shapes
from services import video_text
from services.hudtheme import components, model, styles
from services.mapfetcher.graphicengine.summary_format import _fmt_distance
from services.vdoprocessing.pydeckrecorder.leg_hud import _COMPASS_POINTS, _MODE_ICON_SVG


class Card(NamedTuple):
    html: str
    width: int  # at least this; a `.grow` card gets bigger with long text
    height: int
    font: str = ""  # the theme's own font file, "" for the bundled one
    numbers: str = ""  # the theme's own figures font (counters, stop numbers), "" for none


def _card(kind: str, style: str, theme: Dict, width: int, height: int, **data) -> Card:
    def pattern(name: str, pale: bool, rects: Sequence[Tuple[float, float]], tall, color: str = "") -> Markup:
        """The theme's background pattern over the (left, right) stretches of a card; `color` overrides its own."""
        ident = f"pat-{theme['id']}-{name}"
        defs = string.Template(theme["pattern"]).substitute(
            id=ident, scale=1.154 if pale else 1, color=color or theme["pattern_pale" if pale else "pattern_dark"])
        return Markup(f"<defs>{defs}</defs>" + "".join(
            f'<rect x="{a:g}" y="0" width="{b - a:g}" height="{tall}" fill="url(#{ident})"/>' for a, b in rects))

    shared = {"theme": theme, "scene": Markup(theme["scene"]), "backdrop": Markup(theme["backdrop"]), "pattern": pattern,
              "pin": lambda glyph: model.pin_color(theme, glyph), "width": width, "height": height}
    return Card(styles.render(kind, style, {**shared, **data}), width, height, theme.get("font", ""), theme.get("number_font", ""))


def _walker(colour: str) -> Markup:
    icon = _MODE_ICON_SVG["walking"].replace('fill="#111"', f'fill="{colour}"')
    return Markup(icon.replace("<svg ", '<svg x="19" y="24" width="30" height="30" ', 1))


def mode_icons() -> Dict[str, Markup]:
    """Each travel mode's picture, in the colour of the text around it."""
    return {mode: Markup(icon.replace("#111", "currentColor").replace("<svg ", '<svg width="16" height="16" ', 1))
            for mode, icon in _MODE_ICON_SVG.items()}


def _mode_color(theme: Dict, mode: str) -> str:
    return theme["mode_colors"].get(mode, theme["primary"])


def title_card(theme: Dict, title: str, loop: bool, start: str, end: str, labels: Dict,
               style: str = styles.DEFAULT, size: Tuple[int, int] = (260, 68)) -> Card:
    """`size`: the card's smallest (width, height); a long title still makes it wider."""
    words = labels["themed_hud"]
    return _card("title", style, theme, *size, subtitle=str(labels.get("subtitle") or "").strip(), title=str(title or ""), loop=loop, start=str(start or ""),
                 end=str(end or ""), stamp=words["loop" if loop else "one_way"],
                 route=f'{words["base"]}　{start}' if loop else f"{start} → {end}")


def totals_card(theme: Dict, distance_km: float, seconds: float, labels: Dict, remaining: bool = False,
                leg: bool = False, style: str = styles.DEFAULT,
                most: Optional[Tuple[float, float]] = None, photo: Optional[str] = None, mode: str = "") -> Card:
    """The whole route's distance and time, or (on a leg) what is left of them. `leg`: the leg video's top-right
    banner, this leg's own numbers, without the picture. `most`: the (km, seconds) a counting-down card starts
    at. `photo`: model.photo_scene() of the place ahead, the picture of what is left. `mode`: the leg's travel mode."""
    words, key = labels["themed_hud"], "leg" if leg else "remaining" if remaining else "total"
    angle = 2 * math.pi * min(seconds / 3600.0 / 12.0, 0.9999)  # the clock face's wedge
    most_km, most_seconds = most or (distance_km, seconds)
    return _card("totals", style, theme, 276 if leg or (remaining and not photo) else 372, 76, leg=leg, distance_km=distance_km,
                 distance=_fmt_distance(distance_km), time=video_text.format_duration(labels, seconds),
                 mode_name=words["modes"].get(model.normalize_mode(mode), "") if mode else "",
                 mode_color=_mode_color(theme, model.normalize_mode(mode)) if mode else "",
                 mode_icon=mode_icons().get(model.normalize_mode(mode), "") if mode else "",
                 counting=remaining, most_km=most_km, most_distance=_fmt_distance(most_km),
                 most_time=video_text.format_duration(labels, most_seconds),
                 distance_label=words[f"{key}_distance"], time_label=words[f"{key}_time"],
                 clock_large=int(angle > math.pi),
                 clock_end=f"{16 + 12.5 * math.sin(angle):.2f} {16 - 12.5 * math.cos(angle):.2f}",
                 pictured=not remaining or bool(photo), **({"scene": Markup(photo)} if photo else {}))


def mode_bar(theme: Dict, modes: Sequence[Tuple[str, float, float]], labels: Dict,
             style: str = styles.DEFAULT) -> Card:
    """Distance and time per travel mode as one slim card, one mode to a row. `modes` is model.mode_cards(); the picture alone says which mode a group is."""
    found, icons, names = [], mode_icons(), labels["themed_hud"]["modes"]
    for mode, distance_km, seconds in modes:
        mode = model.normalize_mode(mode)
        found.append({"mode": mode, "color": _mode_color(theme, mode), "walker": _walker(theme["walker"]),
                      "icon": icons.get(mode, ""), "name": names.get(mode, ""),
                      "distance": _fmt_distance(distance_km),
                      "time": video_text.format_duration(labels, seconds)})
    width, height = 240, 40 * len(modes) + 8
    return _card("modes", style, theme, width, height, modes=found)


def strip_card(theme: Dict, segments: Sequence[model.Segment], start: str, end: str,
               style: str = styles.DEFAULT, walked: bool = False, bare: bool = False) -> Card:
    """The whole route as a schematic. The progress along it is drawn over this picture, frame by frame (see
    model.strip_x). Each segment's `start` and `end` are its share (0..1) of the strip's line. `walked`: the picture
    with the route travelled, for a style with data-walked; `bare`: without its ferry (etc.) pictures."""
    spans = model.strip_spans(segments, 0.0, 1.0)
    found = [{"mode": s.mode, "color": _mode_color(theme, s.mode), "glyphs": s.glyphs, "place": s.place,
              "start": left, "end": right} for s, (left, right) in zip(segments, spans)]
    return _card("strip", style, theme, 447, 76, segments=found, start=str(start or ""), end=str(end or ""),
                 walked=walked, bare=bare)


def ferry_card(theme: Dict, style: str = styles.DEFAULT) -> Card:
    return _card("ferry", style, theme, 184, 100)


def next_card(theme: Dict, glyph: str, name: str, previous_glyph: str, previous: str, labels: Dict,
              off_route: bool = False, style: str = styles.DEFAULT) -> Card:
    """The place coming up, its circle coloured as its map pin. A stop-by not connected to the route is
    announced as an extra sight instead of the next stop. A stop-by's card does not name the place before."""
    words = labels["themed_hud"]
    if str(glyph)[:1] in ("+", "・"):
        previous_glyph = previous = ""
    return _card("next", style, theme, 366, 104, glyph=str(glyph), name=str(name or ""),
                 previous_glyph=str(previous_glyph or ""), previous=str(previous or ""),
                 heading=words["extra" if off_route else "next"], previous_label=words["previous"])


def place_card(theme: Dict, glyph: str, name: str, style: str = styles.DEFAULT) -> Card:
    """An attraction clip's place name, top left: the next-stop card's little brother, the stop's number in its
    pin color."""
    return _card("place", style, theme, 220, 64, glyph=str(glyph or ""), name=str(name or ""))


def compass_card(theme: Dict, heading: float, labels: Dict, style: str = styles.DEFAULT) -> Card:
    """The leg video's compass, under the banner."""
    degrees = round(heading) % 360
    points = labels.get("compass_points") or _COMPASS_POINTS
    return _card("compass", style, theme, 84, 114, degrees=degrees, name=points[int((degrees + 22.5) // 45) % 8])


def leg_rail_card(theme: Dict, from_glyph: str, to_glyph: str, share: float,
                  vias: Sequence[Tuple[float, str]] = (), mode: str = "walking",
                  style: str = styles.DEFAULT, layer: str = "bar") -> Card:
    """One leg: the stop left behind, the one ahead, the stop-bys between, and the traveller `share` of the way.
    `layer`: a style with a data-rail line draws the "bar", the "walked" part of it and the "walker" apart, so the
    video can move them without drawing them again."""
    mode = model.normalize_mode(mode)
    icon = _MODE_ICON_SVG.get(mode, _MODE_ICON_SVG["walking"]).replace("#111", theme["icon"])
    width, height = (44, 44) if layer == "walker" else (668, 64)
    return _card("leg_rail", style, theme, width, height, from_glyph=str(from_glyph), to_glyph=str(to_glyph),
                 share=min(1.0, max(0.0, share)), vias=[(s, str(g)) for s, g in vias],
                 color=_mode_color(theme, mode), layer=layer,
                 icon=Markup(icon.replace("<svg ", '<svg width="24" height="24" ', 1)))


def waypoint_texts(wp: Dict, before: Optional[Dict] = None) -> Dict[str, str]:
    """A stop's words for text items (layout.TEXT_SOURCES): its name and its scripts, with the {cue} tags taken out.
    `before`: the stop the walker came from, whose name is "recent_place"."""
    from services.localization.cues import strip_cues

    from services.vdoprocessing.photo_credit import credit_text

    credits = wp.get("imageCredits")
    found = {"place_name": wp.get("name"), "recent_place": (before or {}).get("name"), "route_script": wp.get("arrivingNarration"),
             "attraction_script": wp.get("attractionNarration"), "description": wp.get("outroDescription"),
             "photo_credit": " / ".join(dict.fromkeys(filter(None, map(credit_text, credits.values())))) if isinstance(credits, dict) else ""}
    return {k: " ".join(strip_cues(v)[0].split()) for k, v in found.items() if isinstance(v, str) and v.strip()}


# The user's HTML runs in a sandboxed frame (no scripts) that may load nothing from outside: layouts are shared as files.
_DECOR_HEAD = ('<!doctype html><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
               'style-src \'unsafe-inline\'; img-src data:; font-src data:"><style>html,body{margin:0;height:100%;overflow:hidden}</style>')


def _look(theme: Dict, entry, width: int, height: int) -> Dict:
    """The template's outline, fill, edge and shadow for a banner with a shape or paint of its own; all off otherwise."""
    if not (entry.shape or entry.paint or entry.decor):
        return {"outline": None, "decor": None}
    paint = entry.paint or {}
    # no shape: today's rounded rectangle, drawn the same way as the shapes
    shape = entry.shape or {"kind": "polygon", "points": [[0, 0], [1, 0], [1, 1], [0, 1]], "round": min(0.5, 16 / min(width, height))}
    fill = paint.get("fill")
    # a decorated banner is the HTML alone: no panel, edge or shadow unless the paint asks
    background, text = "transparent" if entry.decor else theme["panel"], theme["text"]
    if fill:
        background, text = _fill_css(fill)
    stroke = paint.get("stroke")
    return {"outline": shapes.outline(shape, width, height), "background": background, "text": text,
            "edge": stroke["color"] if stroke else theme["edge"],
            # px of a 1080-high frame to the 600-high artboard, doubled as the clip keeps the inner half
            "edge_width": 2 * stroke["width"] * 600 / 1080 / entry.scale if stroke else 0 if entry.decor else 6,
            "shadow": paint.get("shadow", not entry.decor),
            "decor": _DECOR_HEAD + entry.decor if entry.decor else None}


def _fill_css(fill: Dict) -> Tuple[str, str]:
    """A fill as a CSS background, and the text color that reads on it (src/features/page/paint.ts textOn)."""
    pairs = zip(*(bytes.fromhex(c[1:]) for c in (fill["color"], fill.get("color2", fill["color"]))))
    text = model._text_on("#" + "".join(f"{(a + b) // 2:02x}" for a, b in pairs))
    if "color2" not in fill:
        return fill["color"], text
    return f"linear-gradient({fill.get('angle', 0) + 90:g}deg,{fill['color']},{fill['color2']})", text


def _mode_tag(theme: Dict, mode) -> Tuple[str, str]:
    """(html, css) of the travel mode as a tag: its icon and name on its own color; ("", "") without a mode."""
    if not mode:
        return "", ""
    mode = model.normalize_mode(mode)
    icon = str(mode_icons().get(mode, "")).replace('width="16" height="16"', 'width="1.1em" height="1.1em"', 1)
    name = video_text.current_labels()["themed_hud"]["modes"].get(mode, "")
    return (Markup("{}<span>{}</span>").format(Markup(icon), name),
            f";display:flex;align-items:center;justify-content:center;gap:.35em;border-radius:3px;background:{_mode_color(theme, mode)};color:#fff")


def _item_css(item: Dict, text: str, width: float, height: float) -> str:
    """What an item's "style" adds after the template's own CSS, "" for none. `width`, `height`: the item's px."""
    style, kind = item.get("style"), item["type"]
    if not style:
        return ""
    css, pin = [], min(width, height)
    fill, shape = style.get("fill"), style.get("shape")
    if kind in ("text", "counter", "stop_number"):
        if "size" in style:
            if kind == "stop_number":
                auto = pin * 0.45
            elif item.get("source") in ("route_script", "attraction_script", "description", "photo_credit"):
                # the template's own `fs` for a script
                auto = min(max((width * height / (max(len(text), 1) * 1.7)) ** 0.5, 10), height * 0.6)
            else:
                auto = height * 0.6
            css.append(f"font-size:{round(auto * style['size'], 2):g}px;--grow:{style['size']:g}")  # render.py _FIT_JS
        if "weight" in style:
            css.append(f"font-weight:{style['weight']:g}")
    if fill:
        background, contrast = _fill_css(fill)
        css.append(f"background:{background}")
    if kind in ("text", "counter", "stop_number", "mode_icon"):  # the icon is drawn in the text color
        color = style.get("color") if kind != "mode_icon" else None
        if color or fill:
            css.append(f"color:{color or contrast}")
    box = (pin, pin) if kind == "stop_number" else (width, height)
    if kind == "stop_number" and (fill or shape):
        css.append(f"border:0;line-height:{pin:g}px")
    if shape:
        points = ",".join(f"{x:g}px {y:g}px" for x, y in shapes.outline(shape, *box))
        css.append(f"border-radius:0;clip-path:polygon({points})")
    return "".join(f";{part}" for part in css)


def custom_card(theme: Dict, entry, values: Dict, style: str = styles.DEFAULT) -> Card:
    """A user-made banner (layout.Entry with items). `values`: "glyph" (the stop number), "kind" (the stop's kind, model.wp_kind), "mode", "photo" (a
    model.photo_scene), "counters" ({source: text}) and "texts" (waypoint_texts); an item whose value is missing is left out."""
    width, height = int(entry.w or 276), int(entry.h or 80)
    shown, entry_h, width_px = [], (entry.h or 80) - 6, int(entry.w or 276)
    for item in entry.items:
        if item.get("kinds") and values.get("kind") not in item["kinds"]:
            continue
        kind, text = item["type"], str(item.get("text", ""))
        html = tag_css = ""
        if components.is_component(kind):
            html = components.render(kind[len(components.PREFIX):], {"glyph": values.get("glyph") or "", "prev_glyph": values.get("prev_glyph") or "",
                                                                      **values.get("counters", {})},
                             item.get("settings"), (item["w"] * (width_px - 6), item["h"] * entry_h), theme)
            if not html:
                continue
        elif kind == "counter":
            text = str(values.get("counters", {}).get(item.get("source"), ""))
        elif kind == "text" and item.get("source") == "mode_name":
            text, tag_css = _mode_tag(theme, values.get("mode"))
            if not text:
                continue
        elif kind == "text" and item.get("source"):
            text = values.get("texts", {}).get(item["source"], "")
            if not text:
                continue
        elif kind == "stop_number":
            text = str(values.get("prev_glyph" if item.get("which") == "prev" else "glyph") or "")
        icon = mode_icons().get(model.normalize_mode(values.get("mode", "walking")))
        if icon:  # as tall as its box
            icon = Markup(icon.replace('width="16" height="16"', f'width="{item["h"] * entry_h:g}" height="{item["h"] * entry_h:g}"', 1))
        if kind == "picture" and not values.get("photo") or kind == "stop_number" and not text:
            continue
        shown.append({**item, "source": item.get("source") or "", "text": text, "icon": icon, "html": html, "scene": Markup(values.get("photo") or ""),
                      "css": (";position:absolute" if kind == "picture" else tag_css) + _item_css(item, text, item["w"] * (width - 6), item["h"] * (height - 6))})
    return _card("custom", style, theme, width, height, items=shown,
                 **_look(theme, entry, width, height),
                 scene_w=model._SCENE_SIZE[0], scene_h=model._SCENE_SIZE[1])
