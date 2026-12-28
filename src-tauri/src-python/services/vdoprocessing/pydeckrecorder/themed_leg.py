# Notes: .agents/pymap/services/vdoprocessing/pydeckrecorder/themed_leg.md

from __future__ import annotations

import base64
import hashlib
import io
import re
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Sequence, Set, Tuple

from services import tuning, video_text
from services.hudtheme import cards, layout, model, render
from services.mapfetcher.graphicengine.summary_format import _fmt_distance
from .pin_icons import NAME_PX

CARDS = ("next", "leg_banner", "compass", "leg_rail", "remaining")
_RAIL_LAYERS = ("walked", "walker")  # pictures of their own, moved over the bar every frame
_RAIL_LINE = re.compile(r'data-rail="\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*"')  # "x0 x1 y", card px
_RAIL_STEPS = 300  # positions on a rail style without layers, each one a picture to draw
_REMAINING_STEPS = 100  # ...and of the figures left
_COMPASS_STEP_DEG = 5
_GAP_PX = 12  # artboard px kept between the rail and the remaining card
_MIN_RAIL_SCALE = 0.4
_PIN_ABOVE_PX, _NAME_BELOW_PX = 60.0, NAME_PX + 8.0  # a map pin stands this far above its point, its name pill below
_MAX_BAND = 0.36  # of the frame height: the most the cards at one edge keep the route out of
_ROOM = {"next": (480, 144), "leg_banner": (276, 80), "compass": (84, 114), "leg_rail": (668, 64),
         "remaining": (276, 76)}  # remaining: 372 wide with a photo
_HIDE_CLASSIC = ("#hud-banner, #hud-chain, #hud-stopcount, #hud-card, #hud-card-img, #hud-compass-wrap "
                 "{ display: none !important; }")

_SHOW_JS = """async (items) => {
    await Promise.all(items.map(async ([name, src, left, top, width, height, pad, cut, alpha]) => {
        const id = 'hud-t-' + name;  // "hud-": photo cards keep off it (stopby_pause.screen_props)
        let box = document.getElementById(id);
        if (!box) {
            box = document.createElement('div');
            box.id = id;
            box.appendChild(document.createElement('img'));
            document.body.appendChild(box);
        }
        // The traveller is moved by transform: left and top would land it on whole pixels, in visible steps.
        const moved = name === 'leg_rail_walker';
        box.style.opacity = alpha == null ? '' : alpha;
        Object.assign(box.style, { position: 'fixed', zIndex: 1000, left: moved ? '0px' : left + 'px',
                                   top: moved ? '0px' : top + 'px', width: width + 'px', height: height + 'px' });
        if (moved) Object.assign(box.style, { willChange: 'transform', transform: `translate(${left}px, ${top}px)` });
        if (cut != null) box.style.clipPath = `inset(0px ${cut}px 0px 0px)`;
        const img = box.firstChild;
        Object.assign(img.style, { position: 'absolute', left: -pad + 'px', top: -pad + 'px',
                                   width: (width + 2 * pad) + 'px', height: (height + 2 * pad) + 'px' });
        if (img.getAttribute('src') !== src) {
            img.src = src;
            try { await img.decode(); } catch (e) {}
        }
    }));
}"""


def _step(share: float, steps: int) -> float:
    return round(min(1.0, max(0.0, share)) * steps) / steps


class Place(NamedTuple):
    """One entry of the leg's banner: a stop, or a stop-by passed on the way."""
    name: str
    glyph: str
    off_route: bool = False


class _Picture(NamedTuple):
    src: str
    width: float
    height: float


class ThemedLegHud:
    def __init__(
        self, hud: Dict, theme_id: str, mode: str, leg: Tuple[float, float], after: Tuple[float, float],
        stopby_glyphs: Sequence[str] = (), photo: Optional[str] = None, sidecar: Optional[Path] = None,
        texts: Optional[Dict[str, str]] = None, kind: str = "normal", cards_file: Optional[Path] = None,
    ):
        self.text_scale = float(hud.get("text_scale") or 1)  # the editor's Text size; cards are drawn this much bigger
        self._init = {"theme_id": theme_id, "mode": mode, "leg": list(leg), "after": list(after), "stopby_glyphs": list(stopby_glyphs),
                      "photo": photo, "texts": texts or {}, "kind": kind}  # what redraw_cards builds the leg's HUD from
        self._prepared: Dict = {}
        self.theme = model.load_theme(theme_id, bool(hud.get("dark")), hud.get("scene"), hud.get("palette"), look=hud.get("cards"))
        self.theme["pins"].update(hud.get("pins") or {})  # the number circles wear the project's own map pin colors
        self.entries = self._layer_entries = layout.merge(self.theme["layout"], hud.get("layout"))
        if sidecar:  # the leg video is the map and its route alone; the cards are pictures beside it (write_banners)
            self.entries = {**self.entries, **{n: self.entries[n]._replace(show=False) for n in CARDS if n != "compass"}}
        # User-made banners (hud.json keys "custom…"): drawn like the cards above, with the figures the leg starts at.
        self.custom = layout.custom_for(self.entries, "legs", kind)
        self.sidecar = sidecar
        self.trace: Dict[float, float] = {}  # seconds into the leg -> share walked, while the leg renders (sidecar only)
        self.heading_trace: Dict[float, int] = {}  # ...and the compass step (degrees) it points to
        self.window_trace: Dict[float, Tuple[int, int]] = {}  # ...and the (before, coming) stops the next card names
        self._now: Tuple[float, int, Tuple[int, int]] = (0.0, 0, (0, 1))  # share, heading step, window of the last show
        self.windows: List[Tuple[int, int]] = [(0, 1)]
        self.clip_starts: Set[float] = set()  # seconds into the leg at which each clip it was cut into begins
        self.cards_path = cards_file or (sidecar.with_suffix(".cards.json") if sidecar else None)
        self._heading_steps: List[int] = [0]
        self._banners: List[Dict] = []  # the old file's: custom banners and the compass, for page_compose
        self._cards: List[Dict] = []
        # With the page layout on the compass is its own picture beside the leg (write_banners), turning with the walker.
        self.names = tuple(n for n in CARDS if n != "compass") if sidecar else CARDS + self.custom
        self.mode, self.leg, self.after, self.stopby_glyphs = mode, leg, after, list(stopby_glyphs)
        self.texts = texts or {}
        self.kind = kind
        figures = ",".join(f"{km:.2f}/{round(seconds / 60)}" for km, seconds in (leg, after))
        self.fingerprint = f"{hud.get('leg_fingerprint') or hud.get('fingerprint')}-{','.join(self.stopby_glyphs)}-{figures}{'-page' if sidecar else ''}{self._kind_print(kind)}{'-compass' if sidecar and self.entries['compass'].show else ''}{self._texts_print()}"
        self.photo = model.photo_scene(photo) if photo else None
        self.heights: Optional[List[float]] = None
        self.labels: Dict = {}
        self.places: List[Place] = []
        self.vias: List[Tuple[float, str]] = []
        self.unit = 1.0
        self.frame = (1920, 1080)
        self.compass = True
        self.start_heading = 0
        self._pictures: Dict[str, _Picture] = {}  # by card html
        self._shown: Dict[str, Tuple] = {}
        self._rail: Optional[Tuple[float, ...]] = None  # a layered rail's line; None: drawn step by step
        self._layers: Dict[str, cards.Card] = {}

    def _kind_print(self, kind: str) -> str:
        """The stop kind, in the fingerprint only when some banner or item is set for kinds: others render as before."""
        used = any(e.kinds or any(i.get("kinds") for i in e.items) for n, e in self.entries.items() if n.startswith(layout.CUSTOM_PREFIX))
        return f"-{kind}" if used else ""

    def _texts_print(self) -> str:
        """Part of the fingerprint when a banner shows the stop's words, so a changed script re-renders the leg."""
        used = sorted({i["source"] for n in self.custom for i in self.entries[n].items if i.get("source") in layout.TEXT_SOURCES})
        return "-" + hashlib.sha1(repr([self.texts.get(k) for k in used]).encode("utf-8")).hexdigest()[:8] if used else ""

    # --- what each card says -------------------------------------------------

    def places_of(self, banner_items: Sequence[Tuple], dest: str, badges: Sequence, off_route: Set[str]) -> List[Place]:
        found, glyphs = [], iter(self.stopby_glyphs)
        numbered = [i for i, item in enumerate(banner_items) if not item[2]]
        for i, (text, badge, is_stopby) in enumerate(banner_items):
            if is_stopby:
                found.append(Place(str(text), next(glyphs, "・"), str(text) in off_route))
                continue
            if not badge and numbered and i in (numbered[0], numbered[-1]):
                badge = badges[0] if i == numbered[0] else badges[1]
            found.append(Place(str(text), str(badge or "")))
        if not found:
            found = [Place(str(dest), str(badges[1] or ""))]
        return found

    def _next(self, window: Tuple[int, int]) -> cards.Card:
        first, last = (max(0, min(i, len(self.places) - 1)) for i in window)
        coming = self.places[last]
        before = self.places[first] if first != last else Place("", "")
        return cards.next_card(self.theme, coming.glyph, coming.name, before.glyph, before.name, self.labels,
                               off_route=coming.off_route, style=self.entries["next"].style)

    def _card(self, name: str, share: float, heading: float, window) -> Optional[cards.Card]:
        """The card `name` with `share` of the leg walked."""
        style = self.entries[name].style
        if not self.entries[name].show or (name == "compass" and not self.compass):
            return None
        if name.startswith(layout.CUSTOM_PREFIX):
            previous, texts = self._prev_glyph(window), self.texts
            if previous:  # the name beside the number is the same place's, as on the "next" card
                texts = {**texts, "recent_place": self.places[max(0, min(window[0], len(self.places) - 1))].name}
            return cards.custom_card(self.theme, self.entries[name], {
                "glyph": self.places[-1].glyph if self.places else "", "prev_glyph": previous, "mode": self.mode, "photo": self.photo,
                "counters": self._counters(_step(share, _REMAINING_STEPS), window), "texts": texts,
                "kind": self.kind}, style=style)
        if name == "next":
            return self._next(window)
        if name == "leg_banner":
            return cards.totals_card(self.theme, *self.leg, self.labels, leg=True, style=style, mode=self.mode)
        if name == "compass":
            degrees = round(heading / _COMPASS_STEP_DEG) * _COMPASS_STEP_DEG
            return cards.compass_card(self.theme, degrees, self.labels, style=style)
        if name == "leg_rail":
            return self._rail_card("bar", 0.0 if self._rail else _step(share, _RAIL_STEPS))
        left = 1.0 - _step(share, _REMAINING_STEPS)
        return cards.totals_card(self.theme, left * self.leg[0] + self.after[0],
                                 left * self.leg[1] + self.after[1], self.labels, remaining=True, style=style,
                                 most=(self.leg[0] + self.after[0], self.leg[1] + self.after[1]), photo=self.photo, mode=self.mode)

    def _prev_glyph(self, window: Optional[Tuple[int, int]]) -> str:
        """The pin glyph of the stop before the one coming, as the "next" card shows it ("" when it shows none)."""
        if not self.places or not window:
            return ""
        first, last = (max(0, min(i, len(self.places) - 1)) for i in window)
        return self.places[first].glyph if first != last else ""

    def _counters(self, share: float, window: Optional[Tuple[int, int]] = None) -> Dict[str, str]:
        km, seconds = self.leg
        found = {"distance_walked": _fmt_distance(share * km), "distance_left": _fmt_distance((1 - share) * km),
                 "time_left": video_text.format_duration(self.labels, (1 - share) * seconds),
                 "route_distance_left": _fmt_distance((1 - share) * km + self.after[0]),
                 "route_time_left": video_text.format_duration(self.labels, (1 - share) * seconds + self.after[1]),
                 "stop_count": str(sum(1 for at, _ in self.vias if at <= share)),
                 "leg_distance": _fmt_distance(km), "leg_time": video_text.format_duration(self.labels, seconds),
                 "time_elapsed": video_text.format_duration(self.labels, share * seconds), "progress": str(round(share * 100)),
                 # shortcut: the heading the leg starts on; a banner that turned with the walker would need a picture per 5 degrees
                 "heading_degrees": str(self.start_heading), "heading": self._compass_name(self.start_heading)}
        if self.places:
            first, last = (max(0, min(i, len(self.places) - 1)) for i in (window or (0, len(self.places) - 1)))
            found["next_stop"] = self.places[last].name
            if first != last:
                found["prev_stop"] = self.places[first].name
        if self.heights and len(self.heights) > 1:  # the whole profile as "x,y" pairs in 0..1 (y up), for a chart add-on
            low, high = min(self.heights), max(self.heights)
            pick = [self.heights[round(k * (len(self.heights) - 1) / 39)] for k in range(40)]
            found["elevation_points"] = " ".join(f"{k / 39:.3f},{(v - low) / ((high - low) or 1):.3f}" for k, v in enumerate(pick))
        if self.heights:  # shortcut: by point index, not distance; fine while the track is sampled evenly
            at = share * (len(self.heights) - 1)
            low = int(at)
            high = min(low + 1, len(self.heights) - 1)
            found["elevation"] = f"{self.heights[low] + (self.heights[high] - self.heights[low]) * (at - low):.0f} m"
        return found

    def _compass_name(self, degrees: float) -> str:
        points = self.labels.get("compass_points") or cards._COMPASS_POINTS
        return points[int((round(degrees) % 360 + 22.5) // 45) % 8]

    def _rail_card(self, layer: str, share: float = 0.0) -> cards.Card:
        first = self.places[0].glyph if len(self.places) > 1 else ""
        return cards.leg_rail_card(self.theme, first or "S", self.places[-1].glyph or "E", share, self.vias,
                                   self.mode, style=self.entries["leg_rail"].style, layer=layer)

    # --- pictures and places -------------------------------------------------

    def margins(self, frame: Tuple[int, int], top: float, bottom: float) -> Tuple[float, float]:
        most = frame[1] * _MAX_BAND
        for name in self.names:
            edge = self.entries[name].anchor.split("-")[0]
            for _, y0, _, y1 in self.room(frame, [name]) if name != "compass" else []:
                if edge == "top" and y0 > frame[1] / 2:  # the page editor saves every banner from the top left
                    edge = "bottom"
                if edge == "top":
                    top = max(top, min(y1 + _PIN_ABOVE_PX, most))
                elif edge == "bottom":
                    bottom = max(bottom, min(frame[1] - y0 + _NAME_BELOW_PX, most))
        return top, bottom

    def room(self, frame: Tuple[int, int], names: Optional[Sequence[str]] = None) -> List[Tuple[float, float, float, float]]:
        """The boxes (video px) the map's name pills keep clear of."""
        return self._boxes(self.entries, frame, names or self.names)

    def cards_room(self, frame: Tuple[int, int]) -> List[Tuple[float, float, float, float]]:
        """Where the cards end up over the video, even when they are pictures beside the leg rather than drawn into it."""
        return self._boxes(self._layer_entries, frame, CARDS + self.custom)

    def _boxes(self, entries, frame: Tuple[int, int], names: Sequence[str]) -> List[Tuple[float, float, float, float]]:
        unit = frame[1] / layout.LEG_HEIGHT
        out = []
        for name in names:
            entry = entries[name]
            if entry.show:
                custom = name.startswith(layout.CUSTOM_PREFIX)
                wide, high = ((entry.w or 276, entry.h or 80) if custom else self.theme["room"].get(name)
                              or ((372, 76) if name == "remaining" and self.photo else _ROOM[name]))
                size = (wide * unit * entry.scale, high * unit * entry.scale)
                x, y = layout.place(entry, size, frame, unit)
                out.append((x, y, x + size[0], y + size[1]))
        return out

    def prepare(
        self, frame: Tuple[int, int], places: List[Place], vias: Sequence[Tuple[float, str]],
        shares: Sequence[float], headings: Sequence[float], windows: Sequence[Tuple[int, int]],
        compass: bool = True, heights: Optional[Sequence[float]] = None,
    ) -> None:
        self.labels = video_text.current_labels()
        self.frame, self.unit = frame, frame[1] / layout.LEG_HEIGHT
        self.places, self.vias, self.compass = places, list(vias), compass
        self.windows = list(windows)
        self.start_heading = round((headings[0] if headings else 0.0) / _COMPASS_STEP_DEG) * _COMPASS_STEP_DEG % 360
        self._heading_steps = sorted({round(h / _COMPASS_STEP_DEG) * _COMPASS_STEP_DEG % 360 for h in headings} or {0})
        self._prepared = {"frame": list(frame), "places": [list(p) for p in places], "vias": [list(v) for v in vias],
                          "compass": compass, "heights": list(heights) if heights else None, "windows": [list(w) for w in windows],
                          "headings": [headings[0] if headings else 0.0] + [float(h) for h in self._heading_steps]}
        self.heights = list(heights) if heights else None  # per point of the leg's path, for the elevation counter
        self._shown = {}
        self._now = (0.0, self.start_heading, windows[0])
        self._rail, self._layers = None, {}
        if self.entries["leg_rail"].show:
            line = _RAIL_LINE.search(self._rail_card("bar").html)
            if line:
                self._rail = tuple(float(v) for v in line.groups())
                self._layers = {layer: self._rail_card(layer) for layer in _RAIL_LAYERS}
        wanted: Dict[str, Dict[str, cards.Card]] = {name: {} for name in self.names}

        def add(name, *state) -> None:
            if name not in wanted:
                return
            card = self._card(name, *state)
            if card is not None:
                wanted[name][card.html] = card

        usual = windows[0]
        for share in list(shares) + [0.0, 1.0]:
            add("leg_rail", share, 0.0, usual)
            add("remaining", share, 0.0, usual)
        for heading in headings or [0.0]:
            add("compass", 0.0, heading, usual)
        add("leg_banner", 0.0, 0.0, usual)
        for name in self.names[len(CARDS):]:
            moving = any(i["type"] == "counter" or str(i["type"]).startswith("component:") for i in self.entries[name].items)  # one picture per step it counts
            for share in (list(shares) + [0.0, 1.0]) if moving else [0.0]:
                for window in windows:  # it may name the next or the last stop, which changes at each stop-by
                    add(name, share, 0.0, window)
        for window in windows:
            add("next", 0.0, 0.0, window)
        for card in self._layers.values():
            wanted["leg_rail"][card.html] = card
        for name, found in wanted.items():
            scale = self.unit * self.entries[name].scale
            new = [card for html, card in found.items() if html not in self._pictures]
            for card, picture in zip(new, render.render_cards(new, scale)):
                buffer = io.BytesIO()
                picture.save(buffer, "PNG", compress_level=1)
                pad = 2 * render.PAD * scale
                self._pictures[card.html] = _Picture(
                    "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii"),
                    picture.width - pad, picture.height - pad)
        if self.sidecar:
            self.write_banners(shares)

    def _states(self, name: str, shares: Sequence[float]) -> Tuple[str, Dict[str, Tuple]]:
        """What picks the picture of card `name` ("by"), and per state key the (share, heading, window) it is drawn at."""
        steps = sorted({round(_step(v, _REMAINING_STEPS) * _REMAINING_STEPS) for v in [*shares, 0.0, 1.0]})
        if name == "next":
            return "window", {f"{a}-{b}": (0.0, 0.0, (a, b)) for a, b in self.windows}
        if name == "compass":
            return "heading", {str(d): (0.0, d, (0, 1)) for d in self._heading_steps}
        moving = name in ("leg_rail", "remaining") or any(
            i["type"] == "counter" or str(i["type"]).startswith("component:") for i in self.entries[name].items)
        if moving:
            return "share", {str(k): (k / _REMAINING_STEPS, 0.0, (0, 1)) for k in steps}
        return "none", {"0": (0.0, 0.0, (0, 1))}

    def _draw_states(self, name: str, wanted: Dict[str, Tuple], scale: float) -> Tuple[Dict[str, str], Tuple[int, int]]:
        """Saves one picture per state key next to the sidecar (equal cards share one); returns the file names and the picture size."""
        line = _RAIL_LINE.search(self._rail_card("bar").html) if name == "leg_rail" else None
        if line:  # a layered rail: the bar, the walked line cut off at the traveller, and the traveller, laid together
            return self._draw_rail([float(v) for v in line.groups()], wanted, scale)
        made = {key: self._card(name, *state) for key, state in wanted.items()}
        drawn = {}  # card html -> its (key, card)
        for key, card in made.items():
            drawn.setdefault(card.html, (key, card))
        files = {}
        for (html, (key, _)), picture in zip(drawn.items(), render.render_cards([c for _, c in drawn.values()], scale)):
            file = self.sidecar.with_name(f"{self.sidecar.stem}_{name}_{key}.png")
            picture.save(file)
            files[html] = (file.name, picture.size)
        return {key: files[card.html][0] for key, card in made.items()}, next(iter(files.values()))[1]

    def _draw_rail(self, rail: List[float], wanted: Dict[str, Tuple], scale: float) -> Tuple[Dict[str, str], Tuple[int, int]]:
        x0, x1, line_y = rail
        bar, walked, walker = render.render_cards([self._rail_card(layer) for layer in ("bar", *_RAIL_LAYERS)], scale)
        pad, states = render.PAD * scale, {}
        for key, (share, _, _) in wanted.items():
            at = (x0 + (x1 - x0) * share) * scale
            picture = bar.convert("RGBA")
            picture.alpha_composite(walked.convert("RGBA").crop((0, 0, round(pad + at), walked.height)))
            picture.alpha_composite(walker.convert("RGBA"), (round(pad + at - walker.width / 2), round(pad + line_y * scale - walker.height / 2)))
            file = self.sidecar.with_name(f"{self.sidecar.stem}_leg_rail_{key}.png")
            picture.save(file)
            states[key] = file.name
        return states, bar.size

    def write_banners(self, shares: Sequence[float] = ()) -> None:
        unit = 1080 / layout.LEG_HEIGHT
        frame = (1080 * 16 / 9, 1080)  # the cards go over the whole page, not over the leg's own (maybe narrower) frame
        found = []
        hidden, self.entries = self.entries, self._layer_entries  # the leg's picture hides the built-in cards, these do not
        try:
            for name in [*(n for n in CARDS if n != "compass"), *self.custom, "compass"]:
                entry = self.entries[name]
                if not entry.show or (name == "compass" and not self.compass):
                    continue
                scale, (by, wanted) = unit * entry.scale * self.text_scale, self._states(name, shares)
                states, (width, height) = self._draw_states(name, wanted, scale)
                pad = render.PAD * scale
                x, y = layout.place(entry, (width - 2 * pad, height - 2 * pad), frame, unit)
                found.append({"name": name, "by": by, "states": states,
                              "x": round(x - pad), "y": round(y - pad), "width": width, "height": height,
                              "anim": entry.anim if name in self.custom else "none"})
        finally:
            self.entries = hidden
        self._cards = found
        self._banners = [card for card in found if card["name"] in self.custom or card["name"] == "compass"]
        self._write_sidecar()

    def _write_sidecar(self) -> None:
        from services.projectfiles import write_json_atomic

        times = sorted(self.trace)
        trace = {"seconds": times, "share": [self.trace[t] for t in times],
                 "heading": [self.heading_trace.get(t, 0) for t in times],
                 "window": [list(self.window_trace.get(t, (0, 1))) for t in times],
                 "clip_starts": sorted(self.clip_starts)}
        write_json_atomic(self.sidecar, {"banners": self._banners, "trace": trace}, indent=None)
        draw = {**self._init, **self._prepared, "sidecar": self.sidecar.name}
        write_json_atomic(self.cards_path, {"version": 1, "frame": [1920, 1080], "cards": self._cards, "trace": trace, "draw": draw},
                          indent=None)

    def write_trace(self) -> None:
        """Writes the moments logged so far (log_frame) into the card files."""
        if self.sidecar and self._cards:
            self._write_sidecar()

    def watch(self, sink, fps: float) -> None:
        """Logs every frame `sink` writes. Seconds count from the leg's first frame, across the clips a stop-by pause cuts it into."""
        sink.on_write = lambda count: self.log_frame(count / fps, sink.frame_state["clip_start"] / fps)

    def log_frame(self, seconds: float, clip_start: float = 0.0) -> None:
        """Notes the cards' state for the frame written at `seconds`; frames written without a show (opening, holds) repeat the last."""
        at = round(seconds, 4)
        self.trace[at], self.heading_trace[at], self.window_trace[at] = self._now
        self.clip_starts.add(round(clip_start, 4))

    def items(self, share: float, heading: float, window: Tuple[int, int], seconds: float = 1e9) -> List[List]:
        placed = {}
        for name in self.names:
            card = self._card(name, share, heading, window)
            if card is None:
                continue
            picture, entry = self._pictures[card.html], self.entries[name]
            scale = self.unit * entry.scale
            width, height = picture.width, picture.height
            for beside in ("leg_banner", "remaining") if name == "leg_rail" else ():
                # The rail gives way to a figures card when they share the foot of a narrow frame.
                other = self.entries[beside]
                if not other.show:
                    continue
                drawn = self._pictures[self._card(beside, share, heading, window).html]
                ow, oh = drawn.width, drawn.height
                ox, oy = layout.place(other, (ow, oh), self.frame, self.unit)
                x, y = layout.place(entry, (width, height), self.frame, self.unit)
                gap = _GAP_PX * self.unit
                if x < ox + ow and ox < x + width + gap and y < oy + oh and oy < y + height:
                    factor = max(_MIN_RAIL_SCALE, min(1.0, max(ox - gap - x, x + width - ox - ow - gap) / width))
                    width, height, scale = width * factor, height * factor, scale * factor
            x, y = layout.place(entry, (width, height), self.frame, self.unit)
            placed[name] = [name, picture.src, round(x, 1), round(y, 1), round(width, 1), round(height, 1),
                            round(render.PAD * scale, 1)]
            if entry.anim != "none" and name.startswith(layout.CUSTOM_PREFIX):
                came = min(1.0, max(0.0, seconds / tuning.CARD_ANIM_SECONDS))
                if entry.anim == "slide":  # from beyond its own edge of the frame
                    placed[name][3] = round(y + (came - 1.0) * (height + y if entry.anchor.startswith("top") else -(height + self.frame[1] - y - height)), 1)
                placed[name] += [None, round(came, 2)]
            if name == "leg_rail" and self._rail:
                x0, x1, line_y = self._rail
                at = (x0 + (x1 - x0) * min(1.0, max(0.0, share))) * scale
                walked, walker = (self._pictures[self._layers[layer].html] for layer in _RAIL_LAYERS)
                shrunk = scale / (self.unit * entry.scale)
                own = (walker.width * shrunk, walker.height * shrunk)
                placed["leg_rail_walked"] = ["leg_rail_walked", walked.src, *placed[name][2:], round(width - at, 2)]
                placed["leg_rail_walker"] = [
                    "leg_rail_walker", walker.src, round(x + at - own[0] / 2, 2),
                    round(y + line_y * scale - own[1] / 2, 2), round(own[0], 1), round(own[1], 1),
                    placed[name][6]]
        changed = [item for name, item in placed.items() if self._shown.get(name) != tuple(item)]
        self._shown.update({item[0]: tuple(item) for item in changed})
        return changed

    def rail_top(self) -> Optional[float]:
        """Where the rail starts from the top, once shown: the elevation card sits above it."""
        shown = self._shown.get("leg_rail")
        return shown[3] if shown and self.entries["leg_rail"].anchor.startswith("bottom") else None

    async def start(self, page) -> None:
        """Hides the classic HUD."""
        await page.add_style_tag(content=_HIDE_CLASSIC)

    async def show(self, page, share: float, heading: float, window, seconds: float = 1e9) -> None:
        self._now = (share, round(heading / _COMPASS_STEP_DEG) * _COMPASS_STEP_DEG % 360, tuple(window))
        items = self.items(share, heading, window, seconds)
        if items:
            await page.evaluate(_SHOW_JS, items)
