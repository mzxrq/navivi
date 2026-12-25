# Notes: .agents/pymap/services/vdoprocessing/videopipeline/narration_step.md

import hashlib
import json
import re
from pathlib import Path
from typing import Optional

from services.localization.cue_alignment import measured_cue_times
from services.localization.cues import cue_tags, strip_cues
from services.localization.localization import is_japanese
from services.localization.sentence_split import SENTENCE_END

from . import audio_step
from .audio_step import OVERVIEW_CUE_KEY, base_narration_script, raw_narration_script, waypoint_cue_key
from .helpers import logger

from services.projectfiles import NARRATION_CUES, OVERVIEW_NARRATION, ROUTE_CACHE, meta_file, meta_path
from services.projectfiles import write_json_atomic
_SENTENCE_END = SENTENCE_END

TAIL_SECONDS = 0.0

MAX_EARLY_ARRIVAL_SECONDS = 3.0
MIN_WALK_SECONDS = 4.0
OVERVIEW_CUE_KINDS = ("n", "go", "start", "extras", "closed", "scene")  # each: settings.auto_cue_<kind>


def _sentences(text: str) -> list[str]:
    # A sentence after an English one keeps the space before it ("while. Along"); after "。" it is dropped, as before.
    out: list[str] = []
    for piece in _SENTENCE_END.split((text or "").strip()):
        if piece.strip():
            out.append(piece.rstrip() if out and out[-1][-1:].isascii() else piece.strip())
    return out


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


class CueStore:

    def __init__(self, project_dir):
        self.path = meta_path(project_dir, NARRATION_CUES)
        try:
            self._data = json.loads(meta_file(project_dir, NARRATION_CUES).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self._data = {}

    def cued_text(self, key: str, base: str, skip: Optional[frozenset] = None) -> Optional[str]:
        entry = self._data.get(key)
        if not entry or entry.get("base") != _hash(base):
            return None
        if skip is not None and entry.get("skip", []) != sorted(skip):
            return None
        return entry.get("text")

    def put_text(self, key: str, base: str, text: str, skip: frozenset = frozenset()) -> None:
        self._data[key] = {"base": _hash(base), "text": text, **({"skip": sorted(skip)} if skip else {})}

    def cue_times_for(self, key: str) -> dict:
        return dict(self._data.get(key, {}).get("cue_times", {}))

    def set_cue_times(self, key: str, times: dict) -> None:
        self._data.setdefault(key, {})["cue_times"] = {t: round(v, 2) for t, v in times.items()}

    def save(self) -> None:
        write_json_atomic(self.path, self._data)


def cued_script(waypoint: dict) -> Optional[str]:
    base = base_narration_script(waypoint)
    if not base or cue_tags(base):
        return base
    arriving = (waypoint.get("arrivingNarration") or "").strip()
    attraction = (waypoint.get("attractionNarration") or waypoint.get("narration") or "").strip()
    if audio_step._ROUTE_ONLY_LEGS and audio_step.has_own_attraction_clip(waypoint):
        attraction = ""  # its attraction clip speaks it (see audio_step)
    if not arriving and not attraction:
        return base
    arriving_sentences = _sentences(arriving)
    out = arriving_sentences[0] if arriving_sentences else ""
    if len(arriving_sentences) >= 2:
        out += "{start}" + "".join(arriving_sentences[1:])
    attraction_sentences = _sentences(attraction)
    if attraction_sentences:
        out += "{end}" + ("" if not out or is_japanese(attraction) else " ") + "".join(attraction_sentences)
    return out if cue_tags(out) else base


def add_default_cues(project_config_path: str) -> int:
    config_path = Path(project_config_path)
    project = json.loads(config_path.read_text(encoding="utf-8"))
    from services import tuning

    if not project.get("settings", {}).get("auto_narration_cues", tuning.DEFAULT_AUTO_NARRATION_CUES):
        return 0
    store = CueStore(config_path.parent)
    added = 0
    for pos, wp in enumerate(project.get("waypoints", [])):
        base = base_narration_script(wp) if isinstance(wp, dict) else None
        if not base:
            continue
        key = waypoint_cue_key(wp, pos)
        cued = cued_script(wp)
        if store.cued_text(key, base) == cued:
            continue
        if cued and cued != base:
            store.put_text(key, base, cued)
            added += 1
    if added:
        store.save()
    return added


def _overview_source_ids(project: dict) -> str:
    import hashlib

    from services.localization.overview_script import overview_style, visible_waypoints
    from services.vdoprocessing.storyboard import of as storyboard_of

    waypoints = [wp for wp in project.get("waypoints", []) if isinstance(wp, dict)]
    numbered = {id(wp) for wp in visible_waypoints(project)}
    last = len(waypoints) - 1

    def mark(i, wp):
        if i in (0, last):
            return ""
        if id(wp) not in numbered:
            return "-"
        return "+" if wp.get("isStopBy") else ""

    ids = ",".join(str(wp.get("id", "")) + mark(i, wp) for i, wp in enumerate(waypoints))
    if not storyboard_of(overview_style(project)).script_intro_in_key:
        return ids
    intro = ((project.get("settings") or {}).get("overview_intro") or "").strip()
    return f"{ids}|course|{hashlib.md5(intro.encode('utf-8')).hexdigest()[:8]}"


def _store_overview_narration(config_path: Path, script: str, source_ids: str) -> None:
    project = json.loads(config_path.read_text(encoding="utf-8"))
    project.update(overview_narration=script, overview_narration_is_auto=True, overview_narration_source_ids=source_ids)
    write_json_atomic(config_path, project)


def needed_overview_script(project: dict) -> Optional[str]:
    """What a script would be written for, when there is none or an automatic one for other stops; else None."""
    if not project.get("waypoints"):
        return None
    current_ids = _overview_source_ids(project)
    was_auto = project.get("overview_narration_is_auto") is True
    if (project.get("overview_narration") or "").strip() and (not was_auto or project.get("overview_narration_source_ids") == current_ids):
        return None  # hand-written, or auto-generated and still fresh
    return current_ids


def ensure_overview_narration(project_config_path: str) -> bool:
    config_path = Path(project_config_path)
    try:
        project = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False

    current_ids = needed_overview_script(project)
    if not current_ids:
        return False

    saved_path = meta_path(config_path.parent, OVERVIEW_NARRATION)
    saved_source = meta_file(config_path.parent, OVERVIEW_NARRATION)
    try:
        saved = json.loads(saved_source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        saved = {}
    if saved.get("source_ids") == current_ids and (saved.get("script") or "").strip():
        _store_overview_narration(config_path, saved["script"], current_ids)
        logger.info("Step 2: reused the saved overview_narration (waypoints unchanged).")
        return False

    from services.localization.overview_script import build_tour_script
    from services.localization.script_engine import script_generator

    try:
        cache = json.loads(meta_file(config_path.parent, ROUTE_CACHE).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        cache = {}
    try:
        generate, model = script_generator(project.get("settings", {}))
        logger.info("Step 2: drafting the overview narration with %s.", model)
        script, _report = build_tour_script(project, cache, generate)
    except Exception as e:
        logger.warning("Step 2: auto overview-narration generation failed: %s", e)
        return False
    if not script:
        return False

    _store_overview_narration(config_path, script, current_ids)
    try:
        write_json_atomic(saved_path, {"source_ids": current_ids, "script": script})
    except OSError as e:
        logger.warning("Step 2: could not save the overview_narration copy: %s", e)
    logger.info("Step 2: auto-generated overview_narration (%d chars).", len(script))
    return True


def add_overview_cues(project_config_path: str) -> bool:
    ensure_overview_narration(project_config_path)

    from services.localization.overview_cues import auto_tag_overview, numbers_in_opening
    from services.localization.overview_script import visible_waypoints

    config_path = Path(project_config_path)
    project = json.loads(config_path.read_text(encoding="utf-8"))
    from services import tuning

    settings = project.get("settings") or {}
    master = settings.get("auto_overview_cues", tuning.DEFAULT_AUTO_OVERVIEW_CUES)
    skip = frozenset(k for k in OVERVIEW_CUE_KINDS if not (master and settings.get(f"auto_cue_{k}", True)))
    base = project.get("overview_narration") or ""
    store = CueStore(config_path.parent)
    if not base.strip():
        return False
    previous = store.cued_text(OVERVIEW_CUE_KEY, base)  # whatever the switches were
    stored = store.cued_text(OVERVIEW_CUE_KEY, base, skip)
    if stored and numbers_in_opening(stored) and not numbers_in_opening(base):
        stored = None  # tagged by an earlier version, which numbered the opening: place them again
    if stored:
        tagged = stored
    else:
        labels = [w.get("label") or w.get("name") or "" for w in visible_waypoints(project)]
        tagged = auto_tag_overview(base, labels, skip) or base
    # A text-led intro cuts its scenes on the opening's {scene} cues (the user's win).
    from .intro_step import intro_style

    style = intro_style(project.get("settings") or {})
    if style != "slideshow" and "scene" not in skip:
        from services.localization.overview_cues import add_scene_cues

        tagged = add_scene_cues(tagged, [s["seconds"] for s in tuning.INTRO_STYLE_SCENES[style]])
    from services.localization.overview_cues import cue_name_mismatches

    for n, said, label in cue_name_mismatches(tagged, [w.get("label") or w.get("name") or "" for w in visible_waypoints(project)]):
        logger.warning(
            "Overview script: {%d} is followed by \"%s\", but stop %d is \"%s\" - the cues land on the wrong places.",
            n, said, n, label or "(no such stop)",
        )
    if tagged == (previous or base):
        return False
    store.put_text(OVERVIEW_CUE_KEY, base, tagged, skip)
    store.save()
    return True


def record_cue_times(project_config_path: str, audio_data: dict) -> None:
    from .audio_step import apply_cued_scripts

    config_path = Path(project_config_path)
    waypoints = json.loads(config_path.read_text(encoding="utf-8")).get("waypoints", [])
    apply_cued_scripts(waypoints, config_path.parent)
    store = CueStore(config_path.parent)
    durations = audio_data.get("audio_durations") or []
    pauses = audio_data.get("audio_pauses") or []
    paths = audio_data.get("audio_paths") or []
    align = (json.loads(config_path.read_text(encoding="utf-8")).get("settings") or {}).get("align_cues_to_voice", True)
    for pos, wp in enumerate(waypoints):
        if not isinstance(wp, dict) or pos >= len(durations) or not durations[pos]:
            continue
        clean, cues = strip_cues(raw_narration_script(wp))
        if cues:
            store.set_cue_times(
                waypoint_cue_key(wp, pos),
                measured_cue_times(
                    paths[pos] if pos < len(paths) else None, cues, clean, durations[pos],
                    pauses[pos] if pos < len(pauses) else [], enabled=align,
                ),
            )
    store.save()


PACE_KINDS = ("slow", "fast", "stop")


def pace_spans(times: dict, piece: int) -> list:
    spans = []
    for kind in PACE_KINDS:
        n = 1
        while f"{kind}{n}" in times:
            start = float(times[f"{kind}{n}"])
            end = float(times.get(f"{kind}end{n}", start))
            if end > start:
                spans.append([piece, kind, start, end])
            n += 1
    spans.sort(key=lambda s: s[2])
    for a, b in zip(spans, spans[1:]):
        a[3] = min(a[3], b[2])
    return [tuple(s) for s in spans if s[3] > s[2]]


def at_spans(times: dict, piece: int) -> list:
    out = []
    for tag, seconds in times.items():
        name, sep, n = tag.partition(":")
        if not (sep and name[:2] == "at" and name[2:].isdigit()):
            continue
        if n.isdigit():
            out.append((piece, float(seconds), int(n)))
        elif re.fullmatch(r"\d+(?:\.\d+)?%", n):
            out.append((piece, float(seconds), n))
    return out


def _mostly_slow(cues: dict, origin: float, deadline: float) -> bool:
    """{slow} spans cover at least 90% of the walk (voice seconds origin … origin + deadline)."""
    end = origin + deadline
    covered = sum(
        max(0.0, min(b, end) - max(a, origin))
        for _, kind, a, b in pace_spans(cues, 0) if kind == "slow"
    )
    return deadline > 0 and covered >= 0.9 * deadline


def leg_walk_plan(
    store: CueStore,
    waypoint: dict,
    pos: int,
    audio_seconds: float,
    natural_seconds: Optional[float] = None,
    use_cues: bool = True,
    max_wait_seconds: float = MAX_EARLY_ARRIVAL_SECONDS,
    ignore_start: bool = False,
) -> Optional[tuple[float, Optional[float], float]]:
    if not audio_seconds or audio_seconds <= 0:
        return None
    cues = store.cue_times_for(waypoint_cue_key(waypoint, pos)) if use_cues else {}
    start = None if ignore_start else cues.get("start")
    origin = start or 0.0
    voice = max(MIN_WALK_SECONDS, audio_seconds - origin - TAIL_SECONDS)  # voice length from the walk's start
    mark = cues.get("end") if cues.get("end") is not None else cues.get("arrive")
    deadline = voice if mark is None or mark <= origin else max(MIN_WALK_SECONDS, min(voice, mark - origin))
    walk_on = max((float(k.split(":", 1)[1]) for k in cues if k.startswith("walkon:")), default=0.0)
    if walk_on > 0:  # {walk on N}: arrives N s after the voice ends, the last stretch on the silent map
        deadline = voice + walk_on
    elif _mostly_slow(cues, origin, deadline):
        max_wait_seconds = 0.0  # a {slow} over the whole walk has nothing to trade against: spend the early wait walking
    if natural_seconds is None:
        walk = deadline
    else:
        walk = max(MIN_WALK_SECONDS, min(deadline, max(natural_seconds, deadline - max_wait_seconds)))
    return walk, start, max(0.0, voice - walk)
