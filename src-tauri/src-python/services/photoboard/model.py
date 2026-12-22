"""Photo board layer settings: defaults, validation, stable key."""
import hashlib
import json
import math
from typing import NamedTuple

PRESETS = ("fade", "slide_up", "pop", "drop", "draw_on", "stamp")
LAYER_IDS = ("photos", "trails", "stamp", "powered_by")
PLACES = ("footer", "center")


class Layer(NamedTuple):
    animation_in: str
    animation_out: str
    start: float | None
    duration: float
    gap: float | None
    hidden: bool
    place: str | None


LEGACY = {
    "photos": Layer("pop", "none", 0.3, 0.35, 0.725, False, None),
    "trails": Layer("draw_on", "none", 0.475, 0.55, 0.725, False, None),
    "stamp": Layer("stamp", "none", None, 0.25, None, False, None),
    "powered_by": Layer("fade", "none", 0.3, 0.6, None, False, "center"),
}


def _seconds(value, default, lo, hi):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return default
    return min(max(float(value), lo), hi)


def read_board(settings: dict) -> dict[str, Layer]:
    board = settings.get("photo_board") if isinstance(settings, dict) else None
    stored = board.get("layers") if isinstance(board, dict) else None
    stored = stored if isinstance(stored, dict) else {}
    out = {}
    for lid, d in LEGACY.items():
        raw = stored.get(lid)
        raw = raw if isinstance(raw, dict) else {}
        pick = lambda key, default: raw[key] if raw.get(key) in PRESETS + (("none",) if key == "out" else ()) else default  # noqa: E731
        start = d.start
        if "start" in raw:
            start = None if raw["start"] is None else _seconds(raw["start"], d.start, 0, 60)
        out[lid] = Layer(
            pick("in", d.animation_in), pick("out", d.animation_out), start,
            _seconds(raw.get("duration"), d.duration, 0.1, 10),
            d.gap if d.gap is None else _seconds(raw.get("gap"), d.gap, 0, 10),
            raw["hidden"] if isinstance(raw.get("hidden"), bool) else d.hidden,
            d.place if d.place is None or raw.get("place") not in PLACES else raw["place"],
        )
    return out


def layers_json(layers: dict[str, Layer]) -> dict:
    return {lid: {"in": l.animation_in, "out": l.animation_out, "start": l.start, "duration": l.duration,
                  "gap": l.gap, "hidden": l.hidden, "place": l.place} for lid, l in layers.items()}


def board_key(settings: dict) -> str:
    raw = json.dumps(layers_json(read_board(settings)), sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]
