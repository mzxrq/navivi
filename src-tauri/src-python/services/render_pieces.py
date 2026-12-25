# Notes: .agents/pymap/services/render_pieces.md
"""Which pieces (voices, photos, clips, legs ...) the next render makes, and which it keeps."""

import copy
import json
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace
from typing import Dict, List, Optional, Set

from services import render_timings, tuning
from services.logger.logger import setup_logger
from services.projectfiles import output_is_valid

logger = setup_logger("RenderPieces")

DEFAULT_SIZE = "1920x1080"
SILENT_LEG_SECONDS = 5.0
OPENING_SECONDS = 8.0  # an overview, intro or outro with no voice and no earlier file to go by

# What each makes again for, of the parts the render manifest records (overview_checkpoint, route2vdo's leg parts).
_OVERVIEW_PARTS = ("route.overview_version", "route.waypoints", "route.photos", "route.map_language", "route.hud",
                   "config.settings.video_text_language", "narration_cues.overview")
_LEG_PARTS = ("route.leg_version", "route.hud", "route.leg_page", "route.leg_storyboard",
              "config.settings.video_text_language")
_LEG_STOP_FIELDS = ("images", "popup_image")


@dataclass
class Piece:
    kind: str
    variant: str  # as render_timings records it
    name: str
    units: float  # characters, photos or seconds of video
    make: bool


def pieces(project_config_path: str) -> List[Piece]:
    """Every piece of the project's video; `make` is False for the ones the next render keeps."""
    from services.vdoprocessing import stopby_visits
    from services.vdoprocessing.videopipeline import audio_step

    switches = audio_step._ROUTE_ONLY_LEGS, stopby_visits._VISIT_ALL
    try:
        return _pieces(project_config_path)
    finally:  # the pipeline sets them itself, at its own time
        audio_step.set_route_only_legs(switches[0])
        stopby_visits.set_visit_all_stopbys(switches[1])


def _pieces(project_config_path: str) -> List[Piece]:
    from services.config.job_config import JobConfigManager
    from services.config.sub_course import read_sub_config
    from services.vdoprocessing.videopipeline import scene_list

    config_path = Path(project_config_path)
    course = _Course(config_path)
    has_sub = bool(_sub_stops(course.config))
    scenes = scene_list.used(scene_list.scenes_of(course.config, has_sub))
    found = course.assets()
    if scene_list.INTRO in scenes and course.settings.get("enable_intro") is not False:
        found.append(course.intro())
    found.append(course.overview())  # rendered along with the legs, whatever the scene list keeps
    legs = course.legs()
    found += legs
    if scene_list.OUTRO in scenes and course.settings.get("enable_outro", tuning.DEFAULT_ENABLE_OUTRO):
        found += course.ending(legs[-1].make if legs else False) if scene_list.FINALE in scenes else []
        found.append(course.outro())
    if scene_list.SUB_COURSE in scenes and has_sub:
        try:
            sub = _Course(*read_sub_config(config_path))  # written only by a render
            found += [replace(p, name=f"sub:{p.name}") for p in [*sub.assets(), *sub.legs()]]
        finally:
            JobConfigManager(config_path)
    seconds = sum(p.units for p in found if p.kind in ("clip", "intro", "overview", "leg", "ending", "outro"))
    size = next((p.variant for p in found if p.kind == "overview"), DEFAULT_SIZE)
    return [*found, Piece("export", size, "export", seconds, True)]


def _sub_stops(config: dict) -> list:
    stops = (config.get("sub_course") or {}).get("waypoints") or []
    return stops if len(stops) > 1 else []


def _media_seconds(path) -> float:
    from services.tts.ttsengine import FFmpegManager

    try:
        return float(FFmpegManager.get_media_duration(str(path))) if output_is_valid(path) else 0.0
    except Exception:
        return 0.0


def _newer(path: Path, than: Path) -> bool:
    try:
        return path.stat().st_mtime > than.stat().st_mtime
    except OSError:
        return False


class _Voice:
    """One narration file: what it says, whether it is made again, and how long it is or will be."""

    def __init__(self, text: str, path: Path, make: bool, chars_per_second: float, script: str = "", locked: bool = False):
        self.chars, self.path, self.make, self.script, self.locked = len(text), path, make, script, locked
        self.seconds = (0.0 if make else _media_seconds(path)) or self.chars / chars_per_second


class _Course:
    """The main course, or the sub course by its own config."""

    def __init__(self, config_path: Path, config: Optional[dict] = None):
        from services.config.job_config import JobConfigManager
        from services.localization.overview_script import _chars_per_second, overview_style
        from services.vdoprocessing.storyboard import of as storyboard_of
        from services.vdoprocessing.stopby_visits import set_visit_all_stopbys
        from services.vdoprocessing.videopipeline import audio_step
        from services.vdoprocessing.videopipeline.helpers import (
            attraction_videos_enabled, project_audio_dir, project_video_dir, skip_rich_media,
        )

        self.config_path = config_path
        self.raw = config or json.loads(config_path.read_text(encoding="utf-8"))
        self.manager = JobConfigManager(config_path)
        self.manager.use(copy.deepcopy(self.raw))
        self.config = copy.deepcopy(self.manager.to_dict())  # with the sharpened photos, as the makers see it
        self.settings = self.config.get("settings") or {}
        self.stops = [w for w in self.config.get("waypoints") or [] if isinstance(w, dict)]
        self.dir = config_path.parent
        self.audio_dir = Path(project_audio_dir(self.dir))
        self.video_dir = Path(project_video_dir(self.config.get("directory_path") or self.dir))
        self.route_dir = self.video_dir / "route"
        self.silent = skip_rich_media(self.settings)
        self.clips_on = attraction_videos_enabled(self.settings)
        self.cps = max(0.1, _chars_per_second(self.config))
        # The same switches the pipeline sets before it reads any script.
        audio_step.set_route_only_legs(self.clips_on)
        set_visit_all_stopbys(storyboard_of(overview_style(self.config)).visit_all_stopbys)
        audio_step.apply_cued_scripts(self.stops, self.dir)
        self.opening: Optional[_Voice] = None
        self.overview_voice: Optional[_Voice] = None
        self.finale_voice: Optional[_Voice] = None
        self.leg_voices: Dict[int, _Voice] = {}
        self.clip_voices: Dict[int, _Voice] = {}
        self._read_voices()
        self._parts: Optional[dict] = None
        self.rendered: dict = {}  # the last render's hash of every input
        self.changed = self._changed_parts()

    # Voices

    def _read_voices(self) -> None:
        from services.vdoprocessing.videopipeline import audio_step as a
        from services.vdoprocessing.videopipeline.helpers import attraction_audio_filename, waypoint_audio_filename

        if self.silent:
            return
        words = a.project_dictionary(self.settings)
        self.client = _voice_client(self.settings, self.audio_dir)

        def voice(script: Optional[str], filename: str, stop: Optional[dict] = None) -> Optional[_Voice]:
            script = a.clean_text(script or "").strip()
            if not script:
                return None
            text, path = a.apply_pronunciation_dictionary(script, words), self.audio_dir / filename
            locked = bool(stop and stop.get("lockNarrationAudio"))
            kept = output_is_valid(path) and (
                locked or (_says(path, text, script, stop, filename) and a._voice_matches(path, self.client)))
            return _Voice(text, path, not kept, self.cps, script, locked)

        opening, rest = a.overview_pieces(self.config, self.dir)
        self.overview_voice = voice(rest, a.OVERVIEW_NARRATION_FILENAME)
        self.opening = voice(opening, a.INTRO_NARRATION_FILENAME) if self.overview_voice else None
        self.finale_voice = voice(a.finale_script(self.config), a.FINALE_NARRATION_FILENAME)
        for i, stop in enumerate(self.stops):
            if not a.is_passed_only(stop):
                self._keep(self.leg_voices, i, voice(
                    a.raw_narration_script(stop), waypoint_audio_filename(i, stop.get("label", f"Waypoint {i + 1}")), stop))
            if not a.no_attraction(stop):
                self._keep(self.clip_voices, i, voice(
                    a._resolve_attraction_narration_script(stop),
                    attraction_audio_filename(i, stop.get("label", f"Waypoint {i + 1}")), stop))

    @staticmethod
    def _keep(voices: Dict[int, _Voice], i: int, voice: Optional[_Voice]) -> None:
        if voice:
            voices[i] = voice

    def _voice_pieces(self) -> List[Piece]:
        from services.vdoprocessing.videopipeline.audio_step import voice_variant

        first = [v for v in (self.overview_voice, self.opening, self.finale_voice) if v]
        rest = [*self.leg_voices.values(), *self.clip_voices.values()]
        if not first and not rest:
            return []
        variant = voice_variant(self.client)
        found = [Piece("voice", variant, v.path.stem, v.chars, v.make) for v in [*first, *rest]]
        starts = _server_starts([v.make for v in first], [v.make for v in rest])
        engine = str(getattr(getattr(self.client, "config", None), "engine", "") or "irodori")
        full = _server_starts([True] * len(first), [True] * len(rest))
        return [Piece("voice_start", engine, "", starts or full, bool(starts)), *found]

    # Photos and clips

    def assets(self) -> List[Piece]:
        photos = self._photos()
        remade = {p.name for p in photos if p.make}
        return [*self._voice_pieces(), *photos, *self._clips(remade)]

    def _photos(self) -> List[Piece]:
        from services.config.upscaled_images import needs_upscale, upscale_enabled
        from services.vdoprocessing.videopipeline import upscale_step

        if not upscale_enabled(self.settings):
            return []
        variant = "gpu" if upscale_step._model_path().is_file() else "cpu"
        return [
            Piece("photo", variant, Path(src).name, 1, not output_is_valid(upscale_step.cached_path(self.dir, src)))
            for src in upscale_step._waypoint_images(self.raw, self.dir) if needs_upscale(src)
        ]

    def _clips(self, remade_photos: Set[str]) -> List[Piece]:
        from services.vdoprocessing.img2vdo import AttractionVideoGenerator
        from services.vdoprocessing.videopipeline import attraction_step, upscale_step

        if not self.clips_on:
            return []
        generator, found = AttractionVideoGenerator(job_config=self.manager), []
        for i, (stop, raw) in enumerate(zip(self.stops, self.raw.get("waypoints") or [])):
            if attraction_step.skip_reason(self.stops, i):
                continue
            voice = self.clip_voices.get(i)
            new_kind = attraction_step.new_clip_kind(stop, generator)
            new_photo = remade_photos & {Path(p).name for p in upscale_step._waypoint_images({"waypoints": [raw]}, self.dir)}
            seconds = voice.seconds if voice else 0.0
            state = attraction_step.clip_state(
                stop, i, generator, seconds, str(voice.path) if voice and not voice.make else None)
            if new_photo:
                state = new_kind
            elif voice and voice.make and state is None:
                state = "refit"
            name = attraction_step.attraction_output_filename(i, stop.get("label", f"waypoint_{i}"))
            made = _media_seconds(generator.output_dir / name) if state is None else 0.0
            length = made or (seconds + tuning.ATTRACTION_NARRATION_TAIL_SECONDS if seconds else SILENT_LEG_SECONDS)
            found.append(Piece("clip", state or new_kind, name, length, state is not None))
        return found

    # Route

    @property
    def parts(self) -> dict:
        """The hash of every input as it is now."""
        from services.vdoprocessing.videopipeline.render_checkpoint import _checkpoint_parts

        if self._parts is None:
            self._parts = _checkpoint_parts(str(self.config_path), {}, None, None, self.raw)
        return self._parts

    def _changed_parts(self) -> Optional[Set[str]]:
        """The parts of the render manifest that differ now; None when there is no manifest to compare with."""
        from services.vdoprocessing.videopipeline.render_checkpoint import _RENDER_MANIFEST_NAME

        try:
            old = json.loads((self.route_dir / _RENDER_MANIFEST_NAME).read_text(encoding="utf-8")).get("input_parts")
        except (OSError, ValueError, AttributeError):
            return None
        if not old:
            return None
        self.rendered = old
        new = self.parts
        return {k for k in set(old) | set(new) if old.get(k) != new.get(k)}

    def _voice_length_changed(self, i: int) -> bool:
        """Whether stop `i`'s arrival line, already made, is not as long as the one its leg was walked to."""
        from services.vdoprocessing.videopipeline.render_checkpoint import _short_hash

        voice, was = self.leg_voices.get(i), self.rendered.get(f"audio_durations[{i}]")
        return bool(voice and was and not voice.make) and _short_hash(round(voice.seconds, 3)) != was

    def _stop_changed(self, i: int, fields) -> bool:
        return any(f"config.waypoints[{i}:{self.stops[i].get('label', '')}].{f}" in (self.changed or ()) for f in fields)

    def _clip_piece(self, kind: str, name: str, path: Path, make: bool, planned: float) -> Piece:
        seconds, size = render_timings.clip_info(path) if output_is_valid(path) else (0.0, "")
        return Piece(kind, size or DEFAULT_SIZE, name, (planned if make and planned else 0) or seconds or OPENING_SECONDS, make)

    def intro(self) -> Piece:
        from services.vdoprocessing.videopipeline.intro_step import intro_voice_seconds

        planned = intro_voice_seconds(self.opening.seconds) if self.opening else 0.0
        return self._clip_piece("intro", "intro", self.video_dir / tuning.INTRO_OUTPUT_FILENAME, True, planned)

    def overview(self) -> Piece:
        path = self.route_dir / "01_overview.mp4"
        voices = [v for v in (self.overview_voice, self.opening) if v]
        remade = any(v.make for v in voices) or bool(self.overview_voice and _newer(self.overview_voice.path, path))
        make = not output_is_valid(path) or remade or bool((self.changed or set()) & set(_OVERVIEW_PARTS))
        planned = self.overview_voice.seconds + 1.0 if remade and self.overview_voice else 0.0
        piece = self._clip_piece("overview", "overview", path, make, planned)
        if not output_is_valid(path) and self.overview_voice:
            piece.units = self.overview_voice.seconds + 1.0
        return piece

    def legs(self) -> List[Piece]:
        return [self.leg(a, b) for a, b in self.leg_ends()]

    def leg_ends(self) -> List[tuple]:
        from services.mapfetcher.mapfetcher import _boundary_positions

        merge = bool(self.settings.get("merge_stopby_waypoints", tuning.DEFAULT_MERGE_STOPBY_WAYPOINTS))
        ends = _boundary_positions(self.stops, merge)
        return list(zip(ends, ends[1:]))

    def leg(self, start: int, end: int, color: bool = True) -> Piece:
        from services.projectfiles import read_json_object
        from services.vdoprocessing.route2vdo import input_hash, leg_clips, pieces_complete
        from services.vdoprocessing.route_inputs import route_inputs_hash
        from services.vdoprocessing.videopipeline.helpers import walk_color

        files = leg_clips(self.route_dir, f"02_waypoint_{start + 1:02d}_*.mp4")
        voices = [self.leg_voices[i] for i in range(start + 1, end + 1) if i in self.leg_voices]
        parts = read_json_object(self.route_dir / f"02_waypoint_{start + 1:02d}_inputs.json").get("parts") or {}
        stops = range(start, end + 1)
        changed = self.changed or set()
        same_name_photo = "route.photos" in changed and not any(
            self._stop_changed(i, _LEG_STOP_FIELDS) for i in range(len(self.stops)))
        length_changed = self._stop_changed(start, ("legSeconds",))
        voiced = any(v.make for v in voices) or any(self._voice_length_changed(i) for i in range(start + 1, end + 1))
        make = (
            not files or not pieces_complete(files) or voiced or length_changed or same_name_photo
            or ("route_inputs" in parts and parts["route_inputs"] != route_inputs_hash(self.stops[start:end + 1]))
            or (color and "kw.walker_color" in parts and parts["kw.walker_color"] != input_hash(walk_color(self.settings, self.stops[start])))
            or bool(changed & set(_LEG_PARTS))
            or any(self._stop_changed(i, _LEG_STOP_FIELDS) for i in stops)
            or any(f"narration_cues.{self.stops[i].get('id') or f'wp{i}'}" in changed for i in range(start + 1, end + 1))
        )
        made = [render_timings.clip_info(f) for f in files]
        seconds = sum(s for s, _ in made)
        if not seconds or voiced or length_changed:
            walk = _set_length(self.stops[start].get("legSeconds"))
            seconds = max(walk, sum(v.seconds for v in voices)) or SILENT_LEG_SECONDS
        size = made[0][1] if made else ""
        return Piece("leg", size or DEFAULT_SIZE, str(start + 1), seconds, make)

    # Ending

    def ending(self, last_leg_made: bool) -> List[Piece]:
        from services.vdoprocessing.videopipeline import finale_step

        finale = finale_step.read_finale(str(self.config_path))
        if finale is None and not last_leg_made:
            return []  # nothing to pull back from: no track, or the last stop has no photo
        voice = (str(self.finale_voice.path), self.finale_voice.seconds) if self.finale_voice else None
        planned = tuning.FINALE_PHOTO_SECONDS + tuning.FINALE_ZOOM_SECONDS + finale_step._hold_seconds(voice)
        make = (last_leg_made or bool(self.finale_voice and self.finale_voice.make)
                or not finale_step.finale_is_current(str(self.config_path)))
        return [self._clip_piece("ending", "ending", self.video_dir / tuning.FINALE_OUTPUT_FILENAME, make, planned)]

    def outro(self) -> Piece:
        from services.vdoprocessing.videopipeline.outro_step import board_is_current

        path = self.video_dir / tuning.OUTRO_OUTPUT_FILENAME
        return self._clip_piece("outro", "outro", path, not board_is_current(str(self.config_path)), 0.0)


def _set_length(seconds) -> float:
    """A stop's legSeconds as the leg walks it; 0 when none is set."""
    from services.vdoprocessing.videopipeline.leg_sequence import MAX_LEG_SECONDS, MIN_LEG_SECONDS

    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or seconds <= 0:
        return 0.0
    return min(MAX_LEG_SECONDS, max(MIN_LEG_SECONDS, float(seconds)))


def _says(path: Path, text: str, script: str, stop: Optional[dict], filename: str) -> bool:
    """Whether a narration file speaks `text`; one from before the notes existed follows its own step's rule."""
    from services.vdoprocessing.videopipeline.audio_step import _spoken_text_matches, _spoken_text_path

    if stop is not None and filename.startswith("02_"):
        return _spoken_text_matches(path, script, stop, text)
    try:
        return _spoken_text_path(path).read_text(encoding="utf-8") == text
    except OSError:
        return stop is not None and text == script


def _server_starts(first: List[bool], rest: List[bool]) -> int:
    """How often the voice server starts: it is stopped before every fourth stop's text, reused ones counted too."""
    starts, running = 0, False
    for count, make in [*((0, m) for m in first), *enumerate(rest, start=1)]:
        if count > 1 and (count - 1) % 4 == 0:
            running = False
        if make and not running:
            starts, running = starts + 1, True
    return starts


def _voice_client(settings: dict, audio_dir: Path):
    """Enough of the voice engine to compare a file's voice with; an engine that isn't installed still has its settings."""
    from services.tts.ttsengine import make_tts_client
    from services.tts.tts_config import tts_config_from_settings

    try:
        return make_tts_client(settings, audio_dir)
    except Exception as exc:
        logger.info("The voice engine isn't ready (%s); going by its settings.", exc)
        return SimpleNamespace(config=tts_config_from_settings(settings))


def wrong_guesses(predicted: List[Piece], made: Set[tuple]) -> List[str]:
    """What `pieces` said before a render against what the render made; the voice server and export aren't compared."""
    skip = ("voice_start", "export")
    expected = {(p.kind, p.name) for p in predicted if p.make and p.kind not in skip}
    really = {m for m in made if m[0] not in skip}
    return sorted([f"{k} {n}: expected, not made" for k, n in expected - really]
                  + [f"{k} {n}: made, not expected" for k, n in really - expected])
