"""The course overview's fixed furniture in a themed design: title, totals, travel modes, progress strip and the
app's stop-by banners, each where the project's layout puts it (services/hudtheme/layout.py)."""

from __future__ import annotations

import re
from contextlib import contextmanager
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

import cv2
import numpy as np

from services import tuning, video_text
from services.hudtheme import cards, layout, model, render
from services.logger.logger import setup_logger
from services.mapfetcher.graphicengine.cards import _blend_card

logger = setup_logger(__name__)

_LINE = re.compile(r'data-line="\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*"')
_SLIDE_PX = 40  # artboard px the travel-mode bar drops in from
_BANNER_GAP_PX = 12  # artboard px kept between the banners and the strip
_MIN_STRIP_SCALE = 0.4  # of its own size, however little room the banners leave it
_NOTICE_FADE_SECONDS = 0.5
Box = Tuple[float, float, float, float]


class _Placed(NamedTuple):
    picture: np.ndarray  # BGRA, with render.PAD of margin around the card
    box: Box  # the card itself, in video px
    scale: float  # video px per card px

    def paste(self, frame: np.ndarray, alpha: float = 1.0, dy: float = 0.0) -> None:
        """Blends the picture onto `frame`, in place; whatever hangs off the frame is cut."""
        pad = render.PAD * self.scale
        x, y = int(round(self.box[0] - pad)), int(round(self.box[1] - pad + dy))
        ph, pw = self.picture.shape[:2]
        h, w = frame.shape[:2]
        left, top, right, bottom = max(0, -x), max(0, -y), min(pw, w - x), min(ph, h - y)
        if right > left and bottom > top:
            _blend_card(frame, self.picture[top:bottom, left:right], x + left, y + top, alpha)


def _track_rows(todo: np.ndarray, done: np.ndarray, middle: float) -> np.ndarray:
    """Per picture column, the row of the strip's route: where the two pictures differ, `middle` interpolated over
    the columns where they don't (dashes, the chips over it)."""
    differs = np.abs(todo.astype(np.int16) - done.astype(np.int16)).max(axis=2) > 24
    found = np.flatnonzero(differs.any(axis=0))
    if not len(found):
        return np.full(todo.shape[1], middle)
    rows = [np.flatnonzero(differs[:, x]).mean() for x in found]
    return np.interp(np.arange(todo.shape[1]), found, rows)


def _with_columns(base: _Placed, other: _Placed, c0: int, c1: int) -> _Placed:
    """`base` with picture columns c0..c1 taken from `other`."""
    picture = base.picture.copy()
    picture[:, c0:c1] = other.picture[:, c0:c1]
    return base._replace(picture=picture)


def _overlaps(a: Box, b: Box, gap: float) -> bool:
    return a[0] < b[2] + gap and b[0] < a[2] + gap and a[1] < b[3] and b[1] < a[3]


def _render(wanted: Dict[str, Tuple[cards.Card, layout.Entry]], w: int, h: int, unit: float) -> Dict[str, _Placed]:
    """Each card's picture at its entry's size, placed on the frame. One browser pass per distinct size."""
    out: Dict[str, _Placed] = {}
    for size in sorted({entry.scale for _, entry in wanted.values()}):
        names = [name for name, (_, entry) in wanted.items() if entry.scale == size]
        k = unit * size
        for name, picture in zip(names, render.render_cards([wanted[n][0] for n in names], k)):
            card_size = (picture.width - 2 * render.PAD * k, picture.height - 2 * render.PAD * k)
            x, y = layout.place(wanted[name][1], card_size, (w, h), unit)
            out[name] = _Placed(np.array(picture)[:, :, [2, 1, 0, 3]], (x, y, x + card_size[0], y + card_size[1]), k)
    return out


class ThemedPanels:
    def __init__(
        self, graphics, hud: Dict, theme_id: str, w: int, h: int, summary: Optional[Dict],
        stops: Sequence[model.Stop], cum: Sequence[float], modes: Sequence[str], loop: bool,
        has_stopbys: bool, has_closed: bool,
    ):
        theme = model.load_theme(theme_id, bool(hud.get("dark")), hud.get("scene"), hud.get("palette"))
        # Pop-up cards, notices and map labels in the cards' own font (the usual one stays as the fallback).
        graphics.FONT_CANDIDATES_REGULAR = [render.font_path("Bold"), *graphics.FONT_CANDIDATES_REGULAR]
        graphics.FONT_CANDIDATES_BOLD = [render.font_path("Black"), *graphics.FONT_CANDIDATES_BOLD]
        entries = layout.merge(theme["layout"], hud.get("layout"))
        unit = h / layout.OVERVIEW_HEIGHT
        labels = video_text.current_labels()
        self.graphics, self.theme, self.unit = graphics, theme, unit
        self.notice_colors = model.notice_colors(theme)

        # The banners first: the strip gives way to them.
        self.show_notices = entries["notices"].show and (has_stopbys or has_closed)
        self.closed_offset, self.notice_dx, self.notice_dy = 0, 0, 0
        banners: List[Box] = []
        if self.show_notices:
            with self.banners():
                if has_stopbys:
                    banners.append(graphics.hud.stopby_notice_box(w, h))
                    self.closed_offset = banners[0][2] - banners[0][0] + int(24 * h / 1080)
                if has_closed:
                    banners.append(graphics.hud.stopby_notice_box(w, h, "closed", self.closed_offset))
            group = (min(b[0] for b in banners), min(b[1] for b in banners),
                     max(b[2] for b in banners), max(b[3] for b in banners))
            x, y = layout.place(entries["notices"], (group[2] - group[0], group[3] - group[1]), (w, h), unit)
            self.notice_dx, self.notice_dy = int(round(x - group[0])), int(round(y - group[1]))
            banners = [(b[0] + self.notice_dx, b[1] + self.notice_dy, b[2] + self.notice_dx,
                        b[3] + self.notice_dy) for b in banners]
        reach = (min(b[0] for b in banners), min(b[1] for b in banners), max(b[2] for b in banners),
                 max(b[3] for b in banners)) if banners else None

        self.segments = model.rename(model.route_segments(cum, modes, stops), hud.get("names") or {})
        start = stops[0][2] if stops else ""
        end = start if loop else stops[-1][2] if stops else ""
        title = str(hud.get("title") or "")
        summary = summary or {}
        km, seconds = summary.get("total_distance_km"), summary.get("total_duration_seconds")
        used = model.mode_cards(summary.get("mode_breakdown"), summary.get("mode_duration"))

        wanted: Dict[str, Tuple[cards.Card, layout.Entry]] = {}

        def want(name: str, build) -> None:
            entry = entries[name]
            if entry.show:
                wanted[name] = (build(entry.style), entry)

        if title:
            size = (372, 76) if hud.get("title_as_totals") else (260, 68)  # the totals card's own size
            want("title", lambda s: cards.title_card(theme, title, loop, start, end, {**labels, "subtitle": hud.get("subtitle")},
                                                   style=s, size=size))
        if km is not None and seconds is not None:
            want("totals", lambda s: cards.totals_card(theme, km, seconds, labels, style=s))
        if used:
            want("modes", lambda s: cards.mode_bar(theme, used, labels, style=s))
        if self.segments:
            want("strip", lambda s: cards.strip_card(theme, self.segments, start, end, style=s))
        # The user's own banners for this clip ("ending" for the finale, else "overview"): still, with the whole
        # route's figures (their counters read the full trip).
        figures = {"distance_walked": "0", "distance_left": cards._fmt_distance(km) if km is not None else "",
                   "stop_count": str(max(0, len(stops) - 2))}
        figures["route_distance_left"] = figures["distance_left"]
        if seconds is not None:
            figures["time_left"] = figures["route_time_left"] = video_text.format_duration(labels, seconds)
        for name in layout.custom_for(entries, hud.get("banners_on") or "overview"):
            wanted[name] = (cards.custom_card(theme, entries[name], {"counters": figures}, style=entries[name].style),
                            entries[name])
        self.cards = _render(wanted, w, h, unit)
        title, figures_card = self.cards.get("title"), self.cards.get("modes")
        if title and figures_card and _overlaps(title.box, figures_card.box, _BANNER_GAP_PX * unit):  # a long title gives way
            left, right = title.box[0], title.box[2]
            factor = max(_MIN_STRIP_SCALE, min(1.0, (figures_card.box[0] - _BANNER_GAP_PX * unit - left) / (right - left)))
            card, entry = wanted["title"]
            self.cards.update(_render({"title": (card, entry._replace(scale=entry.scale * factor))}, w, h, unit))
        if any(s.mode == "ferry" for s in self.segments):  # the trace and the strip carry the themed ferry
            art = render.render_cards([cards.ferry_card(theme)], 1.0)[0]
            graphics.sprites.ferry_art = np.array(art.crop(art.getbbox()))[:, :, [2, 1, 0, 3]]

        strip, gap = self.cards.get("strip"), _BANNER_GAP_PX * unit
        if strip is not None and reach is not None and _overlaps(strip.box, reach, gap):
            room = max(strip.box[2] - (reach[2] + gap), (reach[0] - gap) - strip.box[0])
            factor = max(_MIN_STRIP_SCALE, min(1.0, room / (strip.box[2] - strip.box[0])))
            card, entry = wanted["strip"]
            wanted["strip"] = card, entry._replace(scale=entry.scale * factor)
            self.cards.update(_render({"strip": wanted["strip"]}, w, h, unit))

        self.line = None
        if "strip" in self.cards:
            found = _LINE.search(wanted["strip"][0].html)
            if found:
                self.line = tuple(float(v) for v in found.groups())
                self.spans = model.strip_spans(self.segments, self.line[0], self.line[1])
            else:
                logger.warning("The strip style's data-line is not \"x0 x1 y\": no progress is drawn on it.")
        # The strip with its route travelled, shown up to the traveller, and the route's row in it. bare: per
        # segment with a picture of its own (a ferry), both strips without it, for while the traveller is there.
        self.done: Optional[_Placed] = None
        self.bare: Dict[int, Tuple[_Placed, _Placed]] = {}
        if self.line and "data-walked" in wanted["strip"][0].html:
            entry = wanted["strip"][1]
            kinds = {"done": {"walked": True}, "plain": {"bare": True}, "passed": {"walked": True, "bare": True}}
            drawn = _render({name: (cards.strip_card(theme, self.segments, start, end, style=entry.style, **kind), entry)
                             for name, kind in kinds.items()}, w, h, unit)
            self.done, strip = drawn["done"], self.cards["strip"]
            for n, (segment, span) in enumerate(zip(self.segments, self.spans)):
                if segment.mode != "walking":
                    c0, c1 = (int(round((render.PAD + x) * strip.scale)) for x in span)
                    self.bare[n] = (_with_columns(strip, drawn["plain"], c0, c1),
                                    _with_columns(self.done, drawn["passed"], c0, c1))
            self.track = _track_rows(strip.picture, self.done.picture, (render.PAD + self.line[2]) * strip.scale)
        # Badges and photo cards are laid out clear of wherever the cards ended up.
        self.reserved: List[Box] = [tuple(float(v) for v in c.box) for c in self.cards.values()]
        self.reserved += [tuple(float(v) for v in b) for b in banners]

    def finished(self) -> List[_Placed]:
        """Every card as it stands with the whole route behind (the finale's): the strip travelled to its end."""
        return [self.done if name == "strip" and self.done else card for name, card in self.cards.items()]

    @contextmanager
    def banners(self):
        """The app's stop-by / closed banners as the themed design wants them; restored afterwards."""
        graphics = self.graphics
        saved = (getattr(graphics.hud, "equal_stopby_notices", False), getattr(graphics.hud, "stopby_notice_colors", None))
        graphics.hud.equal_stopby_notices, graphics.hud.stopby_notice_colors = True, self.notice_colors
        try:
            yield
        finally:
            graphics.hud.equal_stopby_notices, graphics.hud.stopby_notice_colors = saved

    def _beckon(self, frame: np.ndarray, box: Box, since: float) -> None:
        """An outline pulsing out of the card at `box`, COURSE_BAR_PULSES times from `since` = 0: it draws the eye to
        the figures being spoken while the map stands still."""
        beat = since / tuning.PERMIT_PULSE_SECONDS
        if not 0 <= beat < tuning.COURSE_BAR_PULSES:
            return
        step, k = beat % 1.0, frame.shape[0] / 1080.0
        grow = int((6 + 18 * step) * k)
        x0, y0, x1, y1 = (int(v) for v in box)
        x0, y0, x1, y1 = x0 - grow, y0 - grow, x1 + grow, y1 + grow
        r = min(int(40 * k) + grow, (y1 - y0) // 2, (x1 - x0) // 2)
        accent = tuple(int(self.theme["accent"][i:i + 2], 16) for i in (5, 3, 1))  # "#RRGGBB" to BGR
        over, thick = frame.copy(), max(2, int(7 * k))
        for a, b in (((x0 + r, y0), (x1 - r, y0)), ((x0 + r, y1), (x1 - r, y1)),
                     ((x0, y0 + r), (x0, y1 - r)), ((x1, y0 + r), (x1, y1 - r))):
            cv2.line(over, a, b, accent, thick, cv2.LINE_AA)
        for centre, turn in (((x0 + r, y0 + r), 180), ((x1 - r, y0 + r), 270), ((x1 - r, y1 - r), 0),
                             ((x0 + r, y1 - r), 90)):
            cv2.ellipse(over, centre, (r, r), turn, 0, 90, accent, thick, cv2.LINE_AA)
        cv2.addWeighted(over, 1.0 - step, frame, step, 0, dst=frame)

    def compose(
        self, frame: np.ndarray, i: int, t: float, dist: float, mode: Optional[str], timing, slide_seconds: float,
    ) -> np.ndarray:
        """The panels over `frame` at time `t`, the trace at `dist` travelling by `mode` (None: not yet moving).
        The travel-mode bar takes `slide_seconds` to drop in."""
        for name, card in self.cards.items():
            if name in ("title", "totals") or name.startswith(layout.CUSTOM_PREFIX):
                card.paste(frame)
        if "modes" in self.cards and t >= timing.stats_at:
            u = min(1.0, (t - timing.stats_at) / slide_seconds)
            u = u * u * (3 - 2 * u)
            self.cards["modes"].paste(frame, alpha=u, dy=-(1 - u) * _SLIDE_PX * self.unit)
            self._beckon(frame, self.cards["modes"].box, t - timing.stats_at - slide_seconds)
        if "strip" in self.cards:
            todo, done, arrived = self.cards["strip"], self.done, t >= timing.trace_end
            on = next((n for n, s in enumerate(self.segments) if dist <= s.end), None)
            # The traveller's own ferry stands in for the strip's: two of them overlapped as it went by.
            if on in self.bare and not arrived and mode and model.normalize_mode(mode) == self.segments[on].mode:
                todo, done = self.bare[on]
            todo.paste(frame)
            self._progress(frame, i, dist, mode, arrived, done)
        if self.show_notices:
            with self.banners():
                for at, kind, offset in ((timing.extras_at if timing.stopbys else None, "stopby", 0),
                                         (timing.closed_at if timing.closed else None, "closed", self.closed_offset)):
                    if at is not None and t >= at:
                        u = min(1.0, (t - at) / _NOTICE_FADE_SECONDS)
                        frame = self.graphics.hud.render_stopby_notice(
                            frame, alpha=u * u * (3 - 2 * u), kind=kind, x_offset=offset + self.notice_dx,
                            y_offset=self.notice_dy)
        return frame

    def _progress(
        self, frame: np.ndarray, i: int, dist: float, mode: Optional[str], arrived: bool, done: Optional[_Placed],
    ) -> None:
        """The part of the strip already travelled, in its walked picture along the route's own shape (a style
        without one: a see-through band), and the traveller at its head until it has arrived (it would hide the E)."""
        if self.line is None or mode is None:
            return
        strip, (x0, _, line_y) = self.cards["strip"], self.line
        k = strip.scale
        start = int(round(strip.box[0] + x0 * k))
        end = int(round(strip.box[0] + model.strip_x(self.segments, self.spans, dist) * k))
        y = int(round(strip.box[1] + line_y * k))
        half = max(2, int(round(5 * k)))
        band = frame[max(0, y - half):y + half, start:max(start, end)]
        if done is not None:
            pad = render.PAD * k
            left, top = int(round(strip.box[0] - pad)), int(round(strip.box[1] - pad))
            c0, c1 = max(0, start - left), max(0, end - left)
            r0, r1 = int(pad) + 1, int(pad + strip.box[3] - strip.box[1])  # inside the card, not its shadow
            part = done.picture[r0:r1, c0:c1]
            x, y0 = left + c0, top + r0
            part = part[:max(0, frame.shape[0] - y0), :max(0, frame.shape[1] - x)]
            if part.size and x >= 0 and y0 >= 0:
                _blend_card(frame, part, x, y0, 1.0)
            if len(self.track):
                y = top + int(round(self.track[min(c1, len(self.track) - 1)]))
        elif band.size:
            colour = np.array([int(self.theme["accent"][j:j + 2], 16) for j in (5, 3, 1)], dtype=np.float32)
            band[:] = np.clip(band * 0.55 + colour * 0.45, 0, 255).astype(np.uint8)
        icon = None if arrived else self.graphics.sprites.transport_icon_sprite(i, 0.0, mode, max(4, int(round(30 * k))))
        if icon is not None:
            self.graphics.sprites.blit_sprite(frame, icon, (icon.shape[1] // 2, icon.shape[0]), end, y + half)


def themed_panels(
    graphics, hud: Optional[Dict], w: int, h: int, summary: Optional[Dict], stops: Sequence[model.Stop],
    cum: Sequence[float], modes: Sequence[str], loop: bool, has_stopbys: bool, has_closed: bool,
) -> Optional[ThemedPanels]:
    """The themed furniture for a project with a `hud` config, else None (the classic look)."""
    if not hud:
        return None
    theme_id = model.resolve_theme(hud.get("theme"), modes, 0.0)  # shortcut: climb unread; "auto" only has sea yet
    if theme_id is None:
        return None
    return ThemedPanels(graphics, hud, theme_id, w, h, summary, stops, cum, modes, loop, has_stopbys, has_closed)
