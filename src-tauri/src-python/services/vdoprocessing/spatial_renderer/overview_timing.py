# Notes: .agents/pymap/services/vdoprocessing/spatial_renderer/overview_timing.md

from typing import Dict, List, Optional, Tuple

import numpy as np

from services import tuning

# Two stops are never closer than this on screen, whatever the cues say.
MIN_STOP_GAP_FRAMES = 6


def intro_card_hold_frames(
    intro_freeze_sec: float, clean_hold_sec: float, bounce_frames: int, fps: int,
    start_cue_sec: Optional[float] = None,
) -> int:
    clean = int(clean_hold_sec * fps)
    hold = max(0, int(intro_freeze_sec * fps) - clean - bounce_frames)
    hold = max(hold, int(round(tuning.OVERVIEW_INTRO_CARD_MIN_SECONDS * fps)))
    if start_cue_sec is not None:
        hold = max(hold, int(round(start_cue_sec * fps)) - clean - 2 * bounce_frames)
    return hold


def intro_frame_count(
    intro_freeze_sec: float, clean_hold_sec: float, bounce_frames: int, fps: int,
    start_cue_sec: Optional[float] = None,
) -> int:
    clean = int(clean_hold_sec * fps)
    hold = intro_card_hold_frames(intro_freeze_sec, clean_hold_sec, bounce_frames, fps, start_cue_sec)
    return clean + bounce_frames + hold + bounce_frames


MIN_SECONDS_AFTER_LAST_CUE = 4.0


def animation_frames(cues: Dict[str, float], start_frames: int, fps: int, min_frames: int = 10) -> int:
    end = cues.get("end")
    numbered = [v for k, v in cues.items() if str(k).isdigit()]
    walk_end = 0
    if end is not None:
        walk_end = int(round(end * fps))
    if numbered:
        walk_end = max(walk_end, int(round((max(numbered) + MIN_SECONDS_AFTER_LAST_CUE) * fps)))
    return max(0, walk_end - start_frames) if walk_end else 0


MAX_WALK_SPEEDUP = 2.5


def stop_targets(
    natural: Dict[int, int], cues: Dict[str, float], start_frames: int, fps: int, total: int,
    holds: Optional[Dict[int, int]] = None, cap_frames: Optional[int] = None,
    min_leg_frames: int = 0,
) -> Dict[int, int]:
    order = sorted(natural)
    if not order:
        return {}
    pinned: Dict[int, float] = {}
    for n in order:
        seconds = cues.get(str(n))
        if seconds is not None:
            pinned[n] = seconds * fps - start_frames - (holds or {}).get(n, 0)
    if not pinned:
        return {}
    last = max(1, total - 1)
    targets: Dict[int, float] = {}
    for idx, n in enumerate(order):
        if n in pinned:
            targets[n] = pinned[n]
            continue
        # Unpinned: spread between the pinned neighbours by natural spacing.
        left_n = max((m for m in order[:idx] if m in pinned), default=None)
        right_n = min((m for m in order[idx + 1:] if m in pinned), default=None)
        lt, ln = (pinned[left_n], natural[left_n]) if left_n is not None else (0.0, 0.0)
        rt, rn = (pinned[right_n], natural[right_n]) if right_n is not None else (float(last), float(last))
        span = rn - ln
        frac = (natural[n] - ln) / span if span > 0 else 0.5
        targets[n] = lt + frac * (rt - lt)
    # strictly increasing, inside the walk
    out: Dict[int, int] = {}
    floor = 0
    previous_natural = 0
    for n in order:
        slowest_allowed = floor + max(
            MIN_STOP_GAP_FRAMES, min_leg_frames, int((natural[n] - previous_natural) / MAX_WALK_SPEEDUP)
        )
        value = max(targets[n], slowest_allowed)
        if cap_frames:  # a leg never takes longer than the cap - but the cap
            value = max(slowest_allowed, min(value, floor + cap_frames))
        value = int(round(min(value, last)))
        value = max(value, floor + 1)
        out[n] = value
        floor = value
        previous_natural = natural[n]
    ceiling = last
    for n in reversed(order):
        if out[n] > ceiling:
            out[n] = ceiling
        ceiling = max(0, out[n] - MIN_STOP_GAP_FRAMES)
    return out


def warp_controls(
    natural: Dict[int, int], targets: Dict[int, int], total: int, source_total: Optional[int] = None,
) -> Tuple[List[float], List[float]]:
    xs, ys = [0.0], [0.0]
    for n in sorted(targets):
        if targets[n] > xs[-1] and natural[n] > ys[-1]:
            xs.append(float(targets[n]))
            ys.append(float(natural[n]))
    last, source_last = float(total - 1), float((source_total or total) - 1)
    if last > xs[-1] and source_last > ys[-1]:
        xs.append(last)
        ys.append(source_last)
    else:
        xs[-1], ys[-1] = last, source_last
    return xs, ys


def warp_path(
    path: np.ndarray, cum: Optional[np.ndarray], xs: List[float], ys: List[float],
    out_len: Optional[int] = None,
) -> Tuple[np.ndarray, Optional[np.ndarray]]:
    n = len(path)
    frames = np.arange(n, dtype=float)
    source = np.clip(np.interp(np.arange(out_len or n, dtype=float), xs, ys), 0, n - 1)
    warped = np.stack(
        [np.interp(source, frames, path[:, 0]), np.interp(source, frames, path[:, 1])], axis=1
    )
    warped_cum = np.interp(source, frames, cum) if cum is not None else None
    return warped, warped_cum


def cap_segments(
    path: np.ndarray, cum: Optional[np.ndarray], marks: List[int], cap_frames: int,
) -> Tuple[np.ndarray, Optional[np.ndarray]]:
    marks = sorted({int(m) for m in marks})
    xs, ys = [0.0], [0.0]
    for a, b in zip(marks, marks[1:]):
        xs.append(xs[-1] + min(b - a, cap_frames))
        ys.append(float(b))
    if xs[-1] >= ys[-1] or len(xs) < 2:
        return path, cum
    return warp_path(path, cum, xs, ys, out_len=int(round(xs[-1])) + 1)


# --- The ending fits the narration -------------------------------------------
MIN_SUMMARY_HOLD_SECONDS = 1.0
MIN_END_PAUSE_SECONDS = 0.5
AUDIO_MATCH_TOLERANCE_SECONDS = 3.0


def ending_seconds(
    recap_hold: float, summary_fade: float, summary_hold: float,
    highlight_hold: float, pause: float, highlight: bool = True,
) -> float:
    """How long the overview's ending takes, from the end of the walk."""
    from services import tuning

    lead = (tuning.BIG_MAP_ZOOM_LEAD_SECONDS + tuning.ENDING_HIGHLIGHT_WAIT_SECONDS + highlight_hold
            if highlight else 0.0)
    return recap_hold + summary_fade + summary_hold + lead + pause


def fit_ending(remaining_audio: float, fixed: float, summary_hold: float, pause: float) -> Tuple[float, float]:
    spare = remaining_audio - fixed - summary_hold - pause
    if spare >= 0:
        return summary_hold + spare, pause
    hold = max(MIN_SUMMARY_HOLD_SECONDS, summary_hold + spare)
    spare += summary_hold - hold
    return hold, max(MIN_END_PAUSE_SECONDS, pause + spare)
