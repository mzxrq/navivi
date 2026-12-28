# Notes: .agents/pymap/services/draft_timeline.md
"""The whole video as a list the editor can show before its media exist, and the jobs that make what is missing."""

import hashlib
import json
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from services import media_facts, tuning
from services.projectfiles import live_cache_dir, meta_dir, output_is_valid, read_json_object, write_atomic
from services.render_estimate import Speed
from services.render_pieces import SILENT_LEG_SECONDS, Piece, _Course, _sub_stops

DRAFT = "draft.json"  # in a walk's live folder: the plan is ahead of the walk's video, if it has one
_ORDER = ("voice", "photos", "walk", "clip", "intro", "overview", "record", "ending", "outro", "sub_course")

# Settings Python never reads: the export's, the editor's own.
APP_ONLY = ("export_", "default_", "map_3d", "auto_dictionary", "route_mode_per_stop", "follow_editor_map_style", "marked_regeneration",
            "narration_language", "show_render_terminal")
# Settings a part never shows; any other one makes it again.
NEVER_SHOWN = (*APP_ONLY, "photo_clip_engine", "tts", "caption", "subtitle", "auto_save", "ai_", "quick_export", "hardware", "min_free",
               "skip_rich", "upscale", "global_pronunciation", "pronunciation", "place_label", "photo_credit", "attraction_fade", "weather")
_NOT_ON_WALKS = (*NEVER_SHOWN, "intro_", "outro_", "enable_", "finale_", "overview_", "line_color", "mode_line_colors", "photo_board",
                 "logo", "summary_")
_NOT_ON_OVERVIEW = (*NEVER_SHOWN, "intro_", "outro_", "enable_intro", "enable_outro", "enable_finale", "enable_attraction_videos",
                    "finale_", "photo_board", "logo")
_OUTRO_SWITCHES = ("hideInOutro", "noOutroBadge")
_WALK_STOP_SKIPS = ("arrivingNarration", "_cued_script", "narration", "attractionNarration", "lineColor", "videos",
                    "videoSound", "imagePans", "imageAi", "imageTransitions", "lockNarrationAudio", *_OUTRO_SWITCHES)


def read_course(config_path) -> _Course:
    return _Course(Path(config_path))


def has_page_layout(config: dict) -> bool:
    from services.page_layout import leg_frame, sections_for

    return bool(sections_for(config, "leg") or sections_for(config, "stop") or leg_frame(config))


# What each part was made from


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def _settings(course: _Course, skips: tuple) -> dict:
    return {k: v for k, v in course.settings.items() if not k.startswith(skips)}


def _said(voice) -> Optional[list]:
    return [voice.script, round(voice.seconds, 3)] if voice else None


def _look(course: _Course, *skips: str) -> dict:
    return {k: v for k, v in course.parts.items() if k.startswith("route.") and k not in skips}


def walk_key(course: _Course, start: int, end: int) -> str:
    """Everything a walk shows but its color, which the editor draws itself."""
    from services.vdoprocessing.route_inputs import photo_inputs_hash
    from services.vdoprocessing.videopipeline.audio_step import no_narration_stop, raw_narration_script

    stops = [{**{k: v for k, v in s.items() if k not in _WALK_STOP_SKIPS}, "quiet": no_narration_stop(s)}
             for s in course.stops[start:end + 1]]
    return _hash([
        stops, photo_inputs_hash([[s.get("images"), s.get("popup_image")] for s in stops]),
        [[_said(course.leg_voices.get(i)), raw_narration_script(course.stops[i])] for i in range(start + 1, end + 1)],
        _look(course, "route.photos", "route.labels", "route.leg_lengths", "route.leg_voice", "route.overview_version",
              "route.overview_flags", "route.storyboard"),
        _settings(course, _NOT_ON_WALKS)])


def _titles(course: _Course) -> list:
    return [course.config.get(k) for k in ("video_title", "video_subtitle", "project_name", "map_language")]


def _key(course: _Course, job: str) -> str:
    kind, _, number = job.partition(":")
    if kind in ("walk", "record"):
        return walk_key(course, *next(leg for leg in course.leg_ends() if leg[0] + 1 == int(number)))
    if kind == "overview":
        return _hash([_look(course, "route.leg_lengths", "route.leg_voice", "route.leg_version", "route.leg_storyboard"),
                      [s.get("lineColor") for s in course.stops], _said(course.overview_voice), _said(course.opening),
                      _settings(course, _NOT_ON_OVERVIEW)])
    if kind == "voice":
        where, _, index = number.partition(":")
        if where == "script":
            return _hash(_script_for(course))
        voices = {"overview": [course.overview_voice, course.opening], "ending": [course.finale_voice]}.get(where) or [
            (course.leg_voices if where == "leg" else course.clip_voices).get(int(index))]
        return _hash([[v.script for v in voices if v],
                      {k: v for k, v in course.settings.items() if k.startswith(("tts", "global_pronunciation", "pronunciation"))}])
    if kind == "clip":
        look = {k: v for k, v in course.settings.items() if k.startswith(("attraction_", "theme", "fps", "photo_", "place_label"))}
        skips = ("arrivingNarration", "_cued_script", *_OUTRO_SWITCHES)
        return _hash([{k: v for k, v in course.stops[int(number)].items() if k not in skips},
                      _said(course.clip_voices.get(int(number))), look])
    if kind == "sub_course":
        return _hash([_sub_stops(course.config), _settings(course, APP_ONLY)])
    own = {k: v for k, v in course.settings.items() if k.startswith((f"{kind}_", "theme", "fps", "photo_board", "logo"))}
    shared = [_titles(course), own, course.parts.get("route.photos"), course.parts.get("route.labels")]
    if kind == "photos":
        return _hash([course.parts.get("route.photos"), course.settings.get("upscale_images")])
    if kind == "ending":
        finale = {k: v for k, v in course.settings.items() if k.startswith("finale_")}
        return _hash([*shared, finale, course.stops[-1], _said(course.finale_voice)])
    if kind == "intro":
        clips = sorted((p.name, int(p.stat().st_mtime)) for p in (course.video_dir / "attraction").glob("04_attraction_*.mp4"))
        return _hash([*shared, clips, _said(course.opening), _said(course.overview_voice)])
    return _hash([*shared, course.parts.get("route.waypoints"), course.settings.get("hud"),
                  [[s.get(k) for k in _OUTRO_SWITCHES] for s in course.stops]])


def _script_for(course: _Course) -> Optional[str]:
    from services.vdoprocessing.videopipeline.narration_step import needed_overview_script

    return None if course.settings.get("ai_features_enabled") is False else needed_overview_script(course.config)


def part_key(config_path, job: str) -> str:
    """Read before the work: an edit made meanwhile leaves the part out of date."""
    return _key(read_course(config_path), job)


def _note(project_dir, job: str) -> Path:
    return meta_dir(project_dir) / "made" / f"{job.replace('record', 'walk').replace(':', '_')}.txt"


def note_made(config_path, job: str, key: str) -> None:
    path = _note(Path(config_path).parent, job)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(path, key)


def walk_folder(project_dir, number: int) -> Path:
    return live_cache_dir(project_dir) / f"{number:02d}"


def note_recorded(config_path, number: int, key: str) -> None:
    """The walk's video has caught up with its plan."""
    note_made(config_path, f"walk:{number}", key)
    (walk_folder(Path(config_path).parent, number) / DRAFT).unlink(missing_ok=True)


def forget_notes(project_dir) -> None:
    """After a whole render, which checks every part itself: all of them are current."""
    for path in (meta_dir(project_dir) / "made").glob("*.txt"):
        path.unlink(missing_ok=True)
    for path in live_cache_dir(project_dir).glob(f"*/{DRAFT}"):
        path.unlink(missing_ok=True)


def _state(course: _Course, job: str, exists: bool, changed: bool) -> str:
    """`changed`: what the render's own checks say, for a part made before there were notes."""
    if not exists:
        return "missing"
    note, key = _note(course.dir, job), _key(course, job)
    try:
        return "ready" if note.read_text(encoding="utf-8") == key else "stale"
    except OSError:
        if changed:
            return "stale"
        note_made(course.config_path, job, key)
        return "ready"


# The list


def draft(config_path: str) -> Dict[str, Any]:
    from services.vdoprocessing import stopby_visits
    from services.vdoprocessing.videopipeline import audio_step

    switches = audio_step._ROUTE_ONLY_LEGS, stopby_visits._VISIT_ALL
    at = time.time()  # of two lists, the one that looked later knows more
    try:
        course = read_course(config_path)
        if has_page_layout(course.config):
            return {"success": True, "at": at, "parts": [], "jobs": [], "page_layout": True}
        drafted = _Draft(course)
        parts, jobs = drafted.build()
        return {"success": True, "at": at, "two_at_once": tuning.two_at_once(), "parts": parts, "jobs": jobs, **drafted.times()}
    finally:
        media_facts.save()
        audio_step.set_route_only_legs(switches[0])
        stopby_visits.set_visit_all_stopbys(switches[1])


class _Draft:
    def __init__(self, course: _Course):
        from services.vdoprocessing.videopipeline import scene_list

        self.course = course
        has_sub = bool(_sub_stops(course.config))
        listed = tuple(entry["use"] for entry in scene_list.scenes_of(course.config, has_sub))
        intro = course.settings.get("enable_intro") is not False and course.config.get("enable_intro") is not False
        outro = course.settings.get("enable_outro", tuning.DEFAULT_ENABLE_OUTRO)
        finale = outro and course.settings.get("enable_finale", tuning.DEFAULT_ENABLE_FINALE)
        off = {scene_list.INTRO: not intro, scene_list.OUTRO: not outro, scene_list.FINALE: not finale,
               scene_list.SUB_COURSE: not has_sub}
        self.scenes = tuple(s for s in listed if not off.get(s))
        self.lengths: Dict[str, float] = {}
        self.cues: Dict[str, list] = {}
        self.targets: Dict[str, int] = {}
        self.places: Dict[str, str] = {}
        self.about: Dict[str, Tuple[str, List[str]]] = {}  # clip path: (its state, the jobs it waits for)
        self.jobs: Dict[str, str] = {}
        self.pieces: Dict[str, List[Piece]] = {}  # what each job makes, or would make again
        self.recorded: Dict[int, str] = {}
        self.speed = Speed()

    def build(self) -> Tuple[list, list]:
        from services.vdoprocessing.videopipeline import scene_list as s
        from services.vdoprocessing.videopipeline.intro_step import intro_text_items, place_overview_voice
        from services.vdoprocessing.videopipeline.outro_step import outro_text_item
        from services.vdoprocessing.videopipeline.runner import assemble, in_order
        from services.vdoprocessing.videopipeline.timeline_step import _track, legs_clips, scene_clips

        course, config_path, folder = self.course, str(self.course.config_path), str(self.course.dir)
        self._voices()
        photos = [p for p in course._photos() if p.make]
        if photos:
            self.jobs["photos"], self.pieces["photos"] = "missing", photos
        clip_paths = self._photo_clips()
        audio = self._overview_audio()
        voice = place_overview_voice(
            course.settings, audio, bool(course.settings.get("use_narration_cues", True)),
            lambda seconds, _cues: self._scene_file("intro", course.video_dir / tuning.INTRO_OUTPUT_FILENAME, seconds)
            if s.INTRO in self.scenes else None)
        pairs, splits = self._walks()
        overview = s.OVERVIEW in self.scenes
        narration = {
            "audio_paths": self._paths(course.leg_voices), "attraction_audio_paths": self._paths(course.clip_voices),
            "attraction_videos": clip_paths, "waypoints": course.stops, "leg_narration_splits": splits,
            "dissolve_seconds": float(course.settings.get("attraction_fade_seconds", 0.8)),
            "place_label_look": course.settings.get("place_label_look"),
            "photo_credit_look": course.settings.get("photo_credit_look"),
            "overview_audio_path": audio["overview_audio_path"] if overview else None,
            "overview_subtitle_path": self._subtitle(audio["overview_audio_path"]) if overview else None,
            "overview_audio_offset": voice["overview_lead"], "overview_voice_start": voice["voice_start"] if overview else None,
            "intro_path": voice["intro_path"], "intro_audio_path": (voice["intro_voice"] or {}).get("audio_path"),
            "intro_subtitle_path": self._subtitle((voice["intro_voice"] or {}).get("audio_path")),
            "planned": {"lengths": self.lengths, "cues": self.cues, "targets": self.targets, "places": self.places},
        }
        clips = {s.LEGS: legs_clips(folder, pairs, narration)}
        if overview:
            piece = course.overview()
            path = self._scene_file("overview", course.route_dir / "01_overview.mp4", piece.units, piece.make)
            clips[s.OVERVIEW] = scene_clips(s.OVERVIEW, folder, path, narration)
        if voice["intro_path"]:
            narration["intro_text"] = intro_text_items(
                config_path, use_llm=False, duration_sec=voice["intro_seconds"], cue_times=voice["intro_cues"])
            clips[s.INTRO] = scene_clips(s.INTRO, folder, voice["intro_path"], narration)
        if s.OUTRO in self.scenes:
            narration["outro_text"] = outro_text_item(config_path)
            clips[s.OUTRO] = scene_clips(s.OUTRO, folder, self._scene_file(
                "outro", course.video_dir / tuning.OUTRO_OUTPUT_FILENAME, lambda: course.outro().units), narration)
        if s.FINALE in self.scenes:
            clips[s.FINALE] = scene_clips(s.FINALE, folder, self._ending(), narration)
        tracks = [self._part(_track(i, clip), clip.path) for i, clip in enumerate(assemble(in_order(clips, self.scenes)))]
        if s.SUB_COURSE in self.scenes:
            tracks = self._with_sub_course(tracks)
        return tracks, self._job_list()

    def _part(self, track: dict, path: str) -> dict:
        state, jobs = self.about[path]
        track.update(state=state, jobs=[j for j in jobs if self.jobs.get(j, "ready") != "ready"])
        if state != "ready":
            track["video_duration"] = round(self.lengths[path], 3)
        if track["audio_path"] and not output_is_valid(Path(track["audio_path"])):
            track.update(audio_path=None, voice="estimated")
        return track

    def _job_list(self) -> list:
        first = next((j for j in self.jobs if j.startswith("walk:")), None)
        first = first if self.jobs.get(first) == "missing" else None
        listed = sorted(self.jobs, key=lambda j: (j != first, _ORDER.index(j.partition(":")[0])))  # stable: play order within a kind
        self._add_server_start([j for j in listed if j.startswith("voice:") and j != "voice:script"])
        return [{"id": j, "kind": j.partition(":")[0], "state": self.jobs[j], "key": _key(self.course, j),
                 "seconds": self._seconds(j)} for j in listed]

    def _add_server_start(self, voices: List[str]) -> None:
        """The first voice to be made starts the voice server, which is kept for the others."""
        first = next((j for j in voices if self.jobs[j] != "ready"), voices[0] if voices else None)
        if first and self.pieces[first]:
            engine = self.pieces[first][0].variant.partition(":")[0] or "irodori"
            self.pieces[first].append(Piece("voice_start", engine, "", 1, True))

    def _seconds(self, job: str) -> float:
        kind = "script" if job == "voice:script" else job.partition(":")[0]
        return self.speed.part(kind, self.pieces.get(job, []), self.jobs[job] != "ready")

    def times(self) -> dict:
        records = {str(n): self.speed.part("record", self.pieces[f"record:{n}"], state != "ready")
                   for n, state in self.recorded.items()}
        return {"record_seconds": records, "export_rates": self.speed.export_rates(), "measured": self.speed.measured}

    # Voices

    def _voices(self) -> None:
        from services.vdoprocessing.videopipeline import scene_list as s

        course = self.course
        if s.OVERVIEW in self.scenes and _script_for(course):
            self.jobs["voice:script"] = "stale" if output_is_valid(course.route_dir / "01_overview.mp4") else "missing"
        first = [v for v in (course.overview_voice, course.opening) if v]
        if first:
            self._voice_job("voice:overview", *first)
        for i in range(len(course.stops)):
            for kind, voices in (("leg", course.leg_voices), ("stop", course.clip_voices)):
                if i in voices and (kind, i) != ("leg", 0):  # no walk goes to the first stop
                    self._voice_job(f"voice:{kind}:{i}", voices[i])
        if course.finale_voice:
            self._voice_job("voice:ending", course.finale_voice)

    def _voice_job(self, job: str, *voices) -> None:
        from services.localization.subtitle import SubtitleBuilder
        from services.vdoprocessing.videopipeline.audio_step import voice_variant

        making = [v for v in voices if v.make] or [v for v in voices if not v.locked]
        self.pieces[job] = [Piece("voice", voice_variant(self.course.client), v.path.stem, v.chars, v.make) for v in making]
        states = []
        for v in voices:
            here = output_is_valid(v.path)
            states.append("ready" if not v.make else "stale" if here else "missing")
            self.lengths[str(v.path)] = v.seconds
            self.cues[str(v.path)] = [asdict(c) for c in SubtitleBuilder.build(v.script, v.seconds, [])]  # until there is an .srt
        self.jobs[job] = next((s for s in ("missing", "stale") if s in states), "ready")

    def _paths(self, voices: dict) -> list:
        return [str(voices[i].path) if i in voices else None for i in range(len(self.course.stops))]

    def _subtitle(self, audio_path: Optional[str]) -> Optional[str]:
        from services.vdoprocessing.videopipeline.helpers import project_subtitle_dir
        from services.vdoprocessing.videopipeline.timeline_step import _find_subtitle

        return _find_subtitle(audio_path, project_subtitle_dir(self.course.dir))

    def _overview_audio(self) -> dict:
        """The overview's voice, as `existing_audio_data` tells of it, by its estimated length until there is one."""
        from services.localization.cues import cue_times, strip_cues
        from services.vdoprocessing.videopipeline.audio_step import overview_pieces

        course = self.course
        opening, rest = overview_pieces(course.config, course.dir)

        def told(voice, tagged) -> Optional[dict]:
            if not voice:
                return None
            clean, cues = strip_cues(tagged)
            return {"audio_path": str(voice.path), "duration_seconds": voice.seconds, "cue_times": cue_times(cues, clean, voice.seconds)}

        main = told(course.overview_voice, rest) or {}
        return {"overview_audio_path": main.get("audio_path"), "overview_audio_duration": main.get("duration_seconds", 0.0),
                "overview_cue_times": main.get("cue_times", {}), "intro_voice": told(course.opening, opening)}

    # Clips

    def _scene_file(self, job: str, path: Path, seconds, changed: bool = False) -> str:
        """`seconds`: how long it will be, or what works that out: only asked when there is no file."""
        here = output_is_valid(path)
        self.jobs[job] = _state(self.course, job, here, changed)
        if not here:
            seconds = (seconds() if callable(seconds) else seconds) or self.course.intro().units
        self.pieces[job] = [self.course._clip_piece(
            job, job, path, self.jobs[job] != "ready", 0.0 if callable(seconds) else seconds or 0.0)]
        return self._file(path, here, seconds, [job, *(["voice:script", "voice:overview"] if job != "outro" else [])])

    def _file(self, path: Path, here: bool, seconds: float, jobs: List[str]) -> str:
        if not here:
            self.lengths[str(path)] = seconds
        self.about[str(path)] = ("ready" if here else "estimated", jobs)
        return str(path)

    def _photo_clips(self) -> List[str]:
        from services.vdoprocessing.img2vdo import AttractionVideoGenerator

        found = []
        folder = Path(AttractionVideoGenerator(job_config=self.course.manager).output_dir)
        for piece in self.course._clips(set()):
            path, i = folder / piece.name, int(piece.name.split("_")[2])
            here = output_is_valid(path)
            self.pieces[f"clip:{i}"] = [piece]
            self.jobs[f"clip:{i}"] = "ready" if not piece.make else "stale" if here else "missing"
            if not here and tuning.ATTRACTION_LABEL_ON_TEXT_TRACK:
                self.places[str(path)] = self.course.stops[i].get("label")
            found.append(self._file(path, here, piece.units, [f"voice:stop:{i}", f"clip:{i}"]))
        return found

    def _ending(self) -> Optional[str]:
        course = self.course
        pieces = course.ending(False)
        if not pieces:
            return None
        path = course.video_dir / tuning.FINALE_OUTPUT_FILENAME
        here = output_is_valid(path)
        self.pieces["ending"] = pieces
        self.jobs["ending"] = "missing" if not here else "stale" if pieces[0].make else "ready"
        return self._file(path, here, pieces[0].units, ["voice:ending", "ending"])

    def _opens_on_last_walk(self) -> bool:
        from services.vdoprocessing.outrocard import _route_badges
        from services.vdoprocessing.videopipeline import scene_list
        from services.vdoprocessing.videopipeline.finale_step import _shrinks

        badges = _route_badges(self.course.stops)
        return scene_list.FINALE in self.scenes and bool(badges) and not _shrinks(self.course.settings, badges[-1][1])

    # Walks

    def _walks(self) -> Tuple[list, dict]:
        # shortcut: a start or end point apart from the first or last stop has a walk of its own, listed once a whole render made it.
        pairs, splits = [], {}
        legs = self.course.leg_ends()
        for start, end in legs:
            found = self._walk(start, end)
            for source, path in found:
                target = self._target(source, end, len(found))
                self.targets[source] = target
                voice = self.course.leg_voices.get(target)
                audio = str(voice.path) if voice else None
                splits[Path(path).stem] = splits[Path(source).stem] = (audio, self._subtitle(audio))
            pairs += found
        if legs and self._opens_on_last_walk():
            last = legs[-1][0] + 1
            self.jobs.setdefault(f"record:{last}", self.recorded[last])
        return pairs, splits

    def _target(self, source: str, end: int, pieces: int) -> Optional[int]:
        from services.vdoprocessing.videopipeline.leg_pieces import piece_entry

        entry = piece_entry(source)
        ids = {s.get("id"): i for i, s in enumerate(self.course.stops) if s.get("id")}
        return ids.get(entry[1]) if entry else end if pieces == 1 else None

    def _walk(self, start: int, end: int) -> List[Tuple[str, str]]:
        """[(where the clip's notes are, the clip)], from its live plan while that is ahead of its video."""
        from services.vdoprocessing.route2vdo import leg_clips, pieces_complete

        course, number = self.course, start + 1
        files = leg_clips(course.route_dir, f"02_waypoint_{number:02d}_*.mp4")
        piece = course.leg(start, end, color=False)
        recorded = self.recorded[number] = _state(course, f"walk:{number}", bool(files) and pieces_complete(files), piece.make)
        jobs = [*(f"voice:leg:{i}" for i in range(start + 1, end + 1)), f"walk:{number}"]
        live = Piece("live", "", str(number), piece.units, True)
        self.pieces[f"record:{number}"], self.pieces[f"walk:{number}"] = [piece], [live]
        if not self._can_be_live(course.stops[start]):
            self.jobs[f"record:{number}"] = recorded
            jobs[-1] = f"record:{number}"
        else:
            folder = walk_folder(course.dir, number)
            ahead, shape = read_json_object(folder / DRAFT), read_json_object(folder / "inputs.json").get("shape") or {}
            if ahead and shape.get("clips"):
                piece.units = live.units = shape["frames"] / float(shape.get("fps") or 24)
                self.jobs[f"walk:{number}"] = "ready" if ahead.get("key") == walk_key(course, start, end) else "stale"
                return self._live(folder, shape, jobs)
            self.jobs[f"walk:{number}"] = recorded
        if files:
            return [(p, p) for p in (self._file(self._padded(f), True, 0.0, jobs) for f in files)]
        path = str(course.route_dir / f"02_waypoint_{number:02d}_{self._name(end)}.mp4")
        return [(path, self._file(Path(path), False, piece.units or SILENT_LEG_SECONDS, jobs))]

    def _live(self, folder: Path, shape: dict, jobs: List[str]) -> List[Tuple[str, str]]:
        fps, clips = float(shape.get("fps") or 24), shape["clips"]
        ends = [*(c["start"] for c in clips[1:]), shape["frames"]]
        found = []
        for clip, stop in zip(clips, ends):
            path = str(self.course.route_dir / clip["file"])
            self.lengths[path] = (stop - clip["start"]) / fps
            self.about[path] = ("live", jobs)
            found.append((str(folder / clip["file"]), path))
        return found

    @staticmethod
    def _padded(clip: Path) -> Path:
        """The copy held on its last frame for a longer narration, when a render left one."""
        padded = clip.with_name(f"{clip.stem}_padded{clip.suffix}")
        return padded if padded.exists() and padded.stat().st_mtime >= clip.stat().st_mtime else clip

    def _can_be_live(self, stop: dict) -> bool:
        mode = str(stop.get("routeMode") or "walking").lower()
        flat = tuning.MODE_ALIASES.get(mode, mode) in tuning.RESIDENTIAL_2D_FALLBACK_MODES
        return not flat and bool(self.course.settings.get("use_pydeck_pedestrian", True))

    def _name(self, end: int) -> str:
        from services.localization.localization import format_waypoint_label
        from services.vdoprocessing.route2vdo import leg_suffix

        course = self.course
        label = course.stops[end].get("label", "Waypoint")
        if end == len(course.stops) - 1:
            label = (course.config.get("end_point") or {}).get("label") or label
        return leg_suffix(format_waypoint_label(label, course.settings.get("subtitle_language", "en")), end)

    def _with_sub_course(self, tracks: list) -> list:
        """The sub course's clips once its job has made them: they have no estimate."""
        from services.config.job_config import JobConfigManager
        from services.config.sub_course import read_sub_config, sub_course_name
        from services.vdoprocessing.videopipeline.sub_course_step import merge_tracks

        path = read_sub_config(self.course.config_path)[0].parent / "timeline.json"
        try:
            sub_course = _Course(*read_sub_config(self.course.config_path))
            pieces = [*sub_course.assets(), *sub_course.legs()]
            making = [p for p in pieces if p.make]
        finally:
            JobConfigManager(self.course.config_path)
        sub, changed = read_json_object(path), bool(making)
        self.pieces["sub_course"] = making or pieces
        self.jobs["sub_course"] = "missing" if not sub.get("video_tracks") else "stale" if changed else "ready"
        if not sub.get("video_tracks"):
            return tracks
        stops = _sub_stops(self.course.config)
        name = sub_course_name(self.course.config) or f"{stops[0].get('label', '')} → {stops[-1].get('label', '')}"
        merged = merge_tracks({"video_tracks": tracks}, sub, name)[0]["video_tracks"]
        return [t if "state" in t else {**t, "state": "ready", "jobs": ["sub_course"] if changed else []} for t in merged]
