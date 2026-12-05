"""Which frame of the walk each card of a leg pops on (no browser)."""

from typing import Dict, List, NamedTuple, Optional, Tuple


class Triggers(NamedTuple):
    stopby: Dict[int, Dict]  # frame -> a connected stop-by: the walk pauses on its photo
    pip: Dict[int, Dict]  # frame -> a place passed: a small card while the walker keeps moving
    wait: Dict[int, Tuple[Dict, float]]  # frame -> (a {view wait} street view, how long the walker stands)
    timed_views: List[Dict]  # {view} street views that pop on the voice, in piece and cue order


def plan_triggers(landmarks: Optional[List[Dict]], smooth_df, wait_spots: List, fps: int) -> Triggers:
    """Connected stop-bys first, then {view wait} spots, then places passed; no two share a frame."""
    stopby_triggers: Dict[int, Dict] = {}
    _stopby_candidates = []
    for lm in (landmarks or []):
        if not (lm.get("connect_to_route") and lm.get("popup_image")) or lm.get("pops_after") is not None:
            continue
        lm_lat, lm_lon = lm.get("lat"), lm.get("lon")
        if lm_lat is None or lm_lon is None:
            continue
        sq_dist = (smooth_df["lat"] - lm_lat) ** 2 + (smooth_df["lon"] - lm_lon) ** 2
        _stopby_candidates.append((lm, sq_dist))
    # Assigned nearest-landmark-first, each claiming the closest
    # frame index not already taken -- two connected stop-bys
    # close enough together to share the same idxmin() used to
    # both just get `stopby_triggers[idx] = lm`, so the second
    # one's write silently clobbered the first: that waypoint's
    # photo pause never fired at all, only the other one's did
    # (at ITS OWN, different marker position) -- looking exactly
    # like "the popup shown isn't for this waypoint".
    for lm, sq_dist in sorted(_stopby_candidates, key=lambda pair: pair[1].min()):
        for idx in sq_dist.to_numpy().argsort():
            idx = int(idx)
            if idx not in stopby_triggers:
                stopby_triggers[idx] = lm
                break

    # Unconnected landmarks with their own photo (the route only
    # passes NEAR these -- see `landmarks` docstring): a small
    # pip card pops in beside the marker as the walker nears it
    # and fades back out, via `_play_stopby_photo_pause`'s own
    # `pip_only` path -- brief, no fullscreen growth, no leg
    # cut, unlike a connected stop-by's arrival. Shares the same
    # nearest-index assignment as stopby_triggers above (and the
    # same taken-index set, so a landmark sitting right beside a
    # connected stop-by's own trigger point never clobbers it).
    pip_triggers: Dict[int, Dict] = {}
    _pip_candidates = []
    # Street view cards with {view} cues pop in on the voice instead (below): the n-th second of the
    # current piece's narration, counted from where it starts in the clip.
    waiting = {id(lm) for _, lm, _ in wait_spots}
    timed_views = sorted(
        (lm for lm in landmarks or [] if lm.get("show_seconds") is not None and id(lm) not in waiting),
        key=lambda lm: (lm["piece"], lm["show_seconds"]),
    )
    # {view wait}: the walk plan brings the walker to the spot on the cue; the card holds it there.
    wait_triggers: Dict[int, Tuple[Dict, float]] = {}
    for walked_s, lm, hold_s in wait_spots:
        k = min(len(smooth_df) - 1, int(round(walked_s * fps)))
        while k in stopby_triggers or k in wait_triggers:
            k += 1
        wait_triggers[k] = (lm, hold_s)
    for lm in (landmarks or []):
        if lm.get("connect_to_route") or not lm.get("popup_image") or lm.get("show_seconds") is not None:
            continue
        lm_lat, lm_lon = lm.get("lat"), lm.get("lon")
        if lm_lat is None or lm_lon is None:
            continue
        sq_dist = (smooth_df["lat"] - lm_lat) ** 2 + (smooth_df["lon"] - lm_lon) ** 2
        _pip_candidates.append((lm, sq_dist))
    _taken_indices = set(stopby_triggers) | set(wait_triggers)
    for lm, sq_dist in sorted(_pip_candidates, key=lambda pair: pair[1].min()):
        for idx in sq_dist.to_numpy().argsort():
            idx = int(idx)
            if idx not in _taken_indices:
                pip_triggers[idx] = lm
                _taken_indices.add(idx)
                break
    return Triggers(stopby_triggers, pip_triggers, wait_triggers, timed_views)
