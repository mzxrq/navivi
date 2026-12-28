# Notes: .agents/pymap/services/vdoprocessing/keyframes.md
"""What moves in the exported video: the twin of the editor's keyframes.ts."""

from typing import List, Optional


def _bezier(a: float, b: float, s: float) -> float:
    return 3 * a * s * (1 - s) ** 2 + 3 * b * s * s * (1 - s) + s ** 3


def eased(ease, p: float) -> float:
    if ease == "jump":
        return 0.0
    if ease == "steady":
        return p
    if not ease:
        return p * p * (3 - 2 * p)
    lo, hi = 0.0, 1.0
    for _ in range(30):
        mid = (lo + hi) / 2
        if _bezier(ease[0], ease[2], mid) < p:
            lo = mid
        else:
            hi = mid
    return _bezier(ease[1], ease[3], lo)


def value_at(keys: Optional[list], t: float) -> Optional[List[float]]:
    if not keys:
        return None
    following = next((i for i, k in enumerate(keys) if k["t"] > t), len(keys))
    if following in (0, len(keys)):
        return keys[max(0, following - 1)]["v"]
    a, b = keys[following - 1], keys[following]
    p = eased(a.get("ease"), (t - a["t"]) / (b["t"] - a["t"]))
    return [v + (w - v) * p for v, w in zip(a["v"], b["v"])]


def pop(p: float) -> float:
    return 1.0 if p >= 1 else max(0.0, 1 + 2.7 * (p - 1) ** 3 + 1.7 * (p - 1) ** 2)
