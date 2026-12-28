# Notes: .agents/pymap/services/localization/card_clearance.md

from typing import Dict, List, Sequence, Tuple

Box = Tuple[float, float, float, float]  # x, y, width, height in px of a 1920x1080 frame

FRAME_W, FRAME_H = 1920, 1080
GAP = 16
BAND = (320, 1600)


def clear_margin(position: str, margin_v: float, block_h: float, cards: Sequence[Box]) -> float:
    if position not in ("top", "bottom"):
        return margin_v
    m = margin_v
    for _ in range(len(cards) + 1):
        top = FRAME_H - m - block_h if position == "bottom" else m
        hit = [c for c in cards if c[0] < BAND[1] and c[0] + c[2] > BAND[0] and c[1] < top + block_h and c[1] + c[3] > top]
        if not hit:
            return m
        m = max(FRAME_H - c[1] + GAP for c in hit) if position == "bottom" else max(c[1] + c[3] + GAP for c in hit)
        if m < 0 or m + block_h > FRAME_H:
            return margin_v
    return margin_v


def cards_during(overlays: Sequence[Dict], start: float, end: float) -> List[Box]:
    out: List[Box] = []
    for o in overlays:
        if o.get("card_box") and float(o["start"]) < end and float(o["end"]) > start:  # one that only pops or fades (keyframes.as_clips)
            out.append(tuple(o["card_box"]))
        if o.get("kind") != "card" or o.get("hidden") or not (float(o["start"]) < end and float(o["end"]) > start):
            continue
        fw, fh = o.get("frame") or (FRAME_W, FRAME_H)
        sx, sy = FRAME_W / fw, FRAME_H / fh
        out.append((o["x"] * sx, o["y"] * sy, o["width"] * sx, o["height"] * sy))
    return out
