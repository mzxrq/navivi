"""Typed view of an overview card popup dict (docs/REFACTORING_PLAN.md Phase 1).

Each type owns a group of popup keys. ``from_popup`` reads them, ``apply`` writes them back. A key the source
did not have stays absent unless the value differs from its default, so ``to_popup(from_popup(d)) == d`` holds
for the keys a type owns. The dict stays the carrier between functions; the types are a read/write view of it,
share its values (lists, ``data``) and never copy them. Never keep one across a stamp: read again.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping, MutableMapping
from dataclasses import dataclass, field, fields, replace
from functools import cache
from typing import Any, Tuple


class _Absent:
    """Marks a key the popup dict did not have. Not None: None is a real value for several keys."""

    def __repr__(self) -> str:
        return "ABSENT"


ABSENT: Any = _Absent()


def known(value: Any, default: Any = None) -> Any:
    """A typed field as the dict code would have read it: an absent key gives `default`."""
    return default if value is ABSENT else value


def scale_if_set(popup: Mapping) -> Any:
    """`card_scale` as the dict code read it: None when the popup never set one. Not the typed default (1.0),
    because `popup.get("card_scale")` was falsy when absent and the map stop test depends on that."""
    return popup["card_scale"] if "card_scale" in popup else None


@dataclass
class _Typed:
    # Keys the source dict actually had; apply() writes them back even when they hold a default.
    _src: frozenset = field(default=frozenset(), compare=False, repr=False)

    @classmethod
    @cache  # per class: from_popup runs inside per-frame loops
    def _defaults(cls) -> tuple:
        return tuple((f.name, f.default) for f in fields(cls) if not f.name.startswith("_"))

    @classmethod
    def from_popup(cls, popup: Mapping):
        kwargs = {name: popup[name] for name, _ in cls._defaults() if name in popup}
        return cls(_src=frozenset(kwargs), **kwargs)

    def apply(self, popup: MutableMapping, force: tuple = ()) -> None:
        """Writes the owned keys. `force` names keys a layout has just stamped, written even at their default."""
        for name, default in self._defaults():
            value = getattr(self, name)
            if value is ABSENT:
                continue
            if name in self._src or name in force or value != default:
                popup[name] = value

    def to_popup(self) -> dict:
        out: dict = {}
        self.apply(out)
        return out

    @classmethod
    def stamp(cls, popup: MutableMapping, **values) -> None:
        """Writes the named keys onto `popup` exactly, even at their default (a layout's fresh stamp)."""
        cls(**values).apply(popup, force=tuple(values))

    @classmethod
    def clear(cls, popup: MutableMapping, **names: bool) -> None:
        """Removes keys: ``CardSpot.clear(popup, beside_box=True)``. A name the type does not own is an error."""
        owned = {name for name, _ in cls._defaults()}
        assert owned.issuperset(names), f"{cls.__name__} does not own {set(names) - owned}"
        for name in names:
            popup.pop(name, None)


@dataclass
class Place(_Typed):
    data: Any = ABSENT
    index: Any = ABSENT
    order: Any = ABSENT
    label: Any = ABSENT
    x: Any = ABSENT
    y: Any = ABSENT
    pin_x: Any = ABSENT
    pin_y: Any = ABSENT

    @property
    def pin(self) -> tuple[Any, Any]:
        """Where the card's leader meets the map: ``pin_x``/``pin_y``, falling back to ``x``/``y``. Not cast:
        the layout does int arithmetic on them."""
        px = self.x if self.pin_x is ABSENT else self.pin_x
        py = self.y if self.pin_y is ABSENT else self.pin_y
        return px, py


@dataclass
class CardSpot(_Typed):
    stay_box: Any = ABSENT
    stay_scale: Any = ABSENT
    beside_box: Any = ABSENT
    card_scale: Any = 1.0
    no_card: Any = False

    def fixed(self, big: bool = False) -> bool:
        """A card with a fixed spot the walk never re-lays out. Truthiness, as the dict code always tested it:
        an absent, None or empty stay_box is not fixed."""
        return (self.stay_box is not ABSENT and bool(self.stay_box)) and not big

    def layout_box(self, big: bool = False):
        """The (x, y) the card is drawn at, or None when it has no spot yet."""
        box = self.stay_box if self.fixed(big) else self.beside_box
        return None if box is ABSENT else box

    def scale(self, big: bool = False) -> float:
        return self.stay_scale if self.fixed(big) else self.card_scale

    def footprint_box(self, footprint: Callable[[float], Tuple[float, float]], big: bool = False):
        """(x0, y0, x1, y1) of the drawn card, or None. `footprint(scale)` gives the card's (w, h)."""
        box = self.layout_box(big)
        if not box:
            return None
        w, h = footprint(self.scale(big))
        x, y = box
        return x, y, x + w, y + h

    def as_beside(self) -> "CardSpot":
        """A copy that draws at its fixed spot as an ordinary beside card (walk_card_hud does this by hand)."""
        return replace(self, beside_box=self.stay_box, card_scale=self.stay_scale)


@dataclass
class PlaceTiming(_Typed):
    expected_frame: Any = ABSENT
    cue_frame: Any = ABSENT
    cue_wait_frames: Any = ABSENT
    depart_frame: Any = ABSENT
    pop_frame: Any = ABSENT
    course_at: Any = ABSENT
    course_dist: Any = ABSENT
    leg_display_seconds: Any = ABSENT
    no_pause: Any = False


@dataclass
class LeaderStyle(_Typed):
    leader_via: Any = ABSENT
    leader_from: Any = ABSENT
    leader_straight: Any = ABSENT
    leader_line_color: Any = ABSENT
    leader_line_width: Any = ABSENT
    leader_dashed: Any = ABSENT
    border_color: Any = ABSENT
    draw_leader_line: Any = ABSENT


@dataclass
class CardStyle(_Typed):
    """How a card is drawn beyond its spot: the named/spotlight card, the pill badge, the caption and badge."""
    is_pill_badge: Any = False
    pill_scale: Any = 1.0
    label_font_scale: Any = 1.0
    spot_label: Any = ABSENT
    named_card: Any = ABSENT
    name_w: Any = ABSENT
    card_badge: Any = ABSENT
    suppress_leader_line: Any = False


@dataclass
class CardState(_Typed):
    big: Any = ABSENT
    standing: Any = ABSENT
    leg_card: Any = ABSENT
    hud_corner: Any = ABSENT
    stopby_group: Any = ABSENT
    stopby_host: Any = ABSENT
    spot_center: Any = ABSENT
    spot_from: Any = ABSENT


@dataclass
class BadgeStyle(_Typed):
    """The recap's pill badges: the color tying a badge to its pin, and whether it sits far from it."""
    recap_line_color: Any = ABSENT
    pin_color: Any = ABSENT
    badge_far: Any = ABSENT
