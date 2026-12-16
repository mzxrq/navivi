"""Step 6: Assemble timeline.json — the final clip order (video + audio + subtitles)."""

import json
import re
from pathlib import Path
from typing import NamedTuple, Optional

from services.addon_sdk import Clip
from services.vdoprocessing.cliptiming import read_audio_offset

from . import scene_list
from .helpers import logger, project_subtitle_dir
from services import tuning
from services.projectfiles import write_json_atomic

# [NOTE] [Core] Waypoint index embedded in attraction clip filenames, e.g. "04_attraction_03_Kabutoyama.mp4" -> waypoint index 3 (matches attraction_step.py's `f"04_attraction_{idx:02d}_{safe_label}.mp4"`).
_ATTRACTION_RE = re.compile(r"04_attraction_(\d+)_")
# Residential-leg clip's embedded 1-based departure-waypoint RAW position
# (matches waypoints.py's chunk_filename and render_step.py's own
# RESIDENTIAL_LEG_RE) — used to look up that leg's narration by position
# instead of a blind per-clip counter, which stop-by leg-merging (a leg can
# skip over a merged-away stop-by) would otherwise throw out of sync with
# audio_paths/subtitle_paths.
from .leg_pieces import _RESIDENTIAL_LEG_RE, piece_entry, piece_leg  # noqa: E402
# Overview clip's fixed filename — hardcoded the same way in
# route2vdo.py/overview.py (no shared tuning.py constant for it).
_OVERVIEW_FILENAME = "01_overview.mp4"


def _read_waypoints(project_dir: str) -> list:
    try:
        with open(Path(project_dir) / "job_config.json", "r", encoding="utf-8") as f:
            return json.load(f).get("waypoints", [])
    except (OSError, json.JSONDecodeError):
        return []


def _unvisited_stopbys(waypoints: list) -> set:
    """0-based positions of waypoints the walker only passes (unconnected
    stop-bys, and waypoints skipped in video export) and return stops (their leg ends on a photo card): no
    attraction clip."""
    from .audio_step import no_attraction
    from .render_look import _is_return_stop

    return {pos for pos, wp in enumerate(waypoints) if no_attraction(wp) or _is_return_stop(waypoints, pos)}


def _waypoint_ids(project_dir: str, waypoints: Optional[list] = None) -> dict:
    """{waypoint id: 0-based position}, from `waypoints` or else the project's job_config.json."""
    waypoints = _read_waypoints(project_dir) if waypoints is None else waypoints
    return {wp.get("id"): pos for pos, wp in enumerate(waypoints) if wp.get("id")}


def _piece_target(source: str, waypoint_ids: dict) -> Optional[int]:
    """0-based position of the waypoint a leg piece walks toward, from the
    leg's _pieces.json (written by route2vdo.py), or None if unknown."""
    entry = piece_entry(source)
    if entry:
        return waypoint_ids.get(entry[1])
    # An older render's plan has no leg number: it is found by the leg's file name.
    src = Path(source)
    match = _RESIDENTIAL_LEG_RE.search(src.name)
    if not match:
        return None
    plan_path = src.parent / f"02_waypoint_{int(match.group(1)):02d}_pieces.json"
    try:
        with open(plan_path, "r", encoding="utf-8") as f:
            pieces = json.load(f).get("pieces", [])
    except (OSError, json.JSONDecodeError):
        return None
    # `source` may be a "_padded" copy (leg_pieces.py); the plan names the original.
    stem = src.stem.replace("_padded", "")
    for entry in pieces:
        if Path(entry.get("file", "")).stem == stem:
            return waypoint_ids.get(entry.get("target_waypoint_id"))
    return None


def _find_subtitle(audio_path: Optional[str], subtitles_dir: Path) -> Optional[str]:
    if not audio_path:
        return None
    candidate = subtitles_dir / f"{Path(audio_path).stem}.srt"
    return str(candidate) if candidate.exists() else None


def _resolve(path: Optional[str]) -> Optional[str]:
    return str(Path(path).resolve()) if path else None


_SRT_TIME_RE = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")
# Matches the editor's MIN_SEGMENT (src/features/editor/model.ts).
_MIN_SEGMENT = 0.5


def _read_srt(path: Optional[str]) -> list[dict]:
    """[{start, end, text}] from an .srt file; [] if missing or unreadable."""
    if not path:
        return []
    try:
        raw = Path(path).read_text(encoding="utf-8-sig")
    except OSError:
        return []
    cues = []
    for block in re.split(r"\n\s*\n", raw.replace("\r", "").strip()):
        lines = block.split("\n")
        for i, line in enumerate(lines):
            m = _SRT_TIME_RE.search(line)
            if not m:
                continue
            g = [int(x) for x in m.groups()]
            start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
            end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
            text = "\n".join(lines[i + 1:]).strip()
            if text:
                cues.append({"start": round(start, 3), "end": round(end, 3), "text": text})
            break
    return cues


def _duration(path: Optional[str]) -> float:
    if not path:
        return 0.0
    from services.tts.ttsengine import FFmpegManager

    try:
        return float(FFmpegManager.get_media_duration(path))
    except Exception as exc:
        logger.warning("Could not probe %s for subtitle timing: %s", path, exc)
        return 0.0


def _clip_length(video: Optional[str], audio: Optional[str], audio_offset: float) -> float:
    """Clip length as the editor and exporter lay it out: video, held for the narration and the
    exporter's AUDIO_END_HOLD_SECONDS after it (each track's `duration`, which the export then uses as is)."""
    narration = audio_offset + _duration(audio) + tuning.AUDIO_END_HOLD_SECONDS if audio else 0.0
    return max(_MIN_SEGMENT, _duration(video), narration)


def _group_route_clips(route_pairs: list) -> tuple:
    """The route clips sorted into the intro, the overview, and the legs (by leg number, in order of appearance).

    Returns (intro pair, overview pair, {leg number: [(source, burned)]}, leg numbers in order).
    """
    intro_pair, overview_pair = None, None
    legs_by_number: dict[int, list[tuple[str, str]]] = {}
    leg_order: list[int] = []
    for source, burned in route_pairs:
        name = Path(source).name
        if name == tuning.INTRO_OUTPUT_FILENAME:
            intro_pair = (source, burned)
        elif name == _OVERVIEW_FILENAME:
            overview_pair = (source, burned)
        else:
            leg = piece_leg(source)
            leg_num = -1 if leg is None else leg
            if leg_num not in legs_by_number:
                legs_by_number[leg_num] = []
                leg_order.append(leg_num)
            legs_by_number[leg_num].append((source, burned))
    return intro_pair, overview_pair, legs_by_number, leg_order


def _attractions_by_waypoint(attraction_pairs: list, unvisited: set) -> dict:
    """0-based waypoint index -> its attraction clips (see _ATTRACTION_RE).

    Unmatched entries fall under key -1 and are still shown, just at the
    end (right before outro) instead of next to a leg they can't be
    matched to.
    """
    attractions_by_idx: dict[int, list[tuple[str, str]]] = {}
    for source, burned in attraction_pairs:
        match = _ATTRACTION_RE.search(Path(source).name)
        wp_idx = int(match.group(1)) if match else -1
        if wp_idx in unvisited:
            continue  # a passed-only waypoint (unconnected stop-by / skipped) has no attraction video
        attractions_by_idx.setdefault(wp_idx, []).append((source, burned))
    return attractions_by_idx


class _Step(NamedTuple):
    """One clip of the legs plan, in play order. `index` is the leg's number (route) or the attraction's 0-based waypoint
    (attraction); -1 when the file name has none. `dissolves` is set for a leg whose end view hands over to the next leg
    (see `_dissolves_into_next`)."""

    kind: str
    source: str
    burned: str
    index: int
    dissolves: bool


def _dissolves_into_next(source: str) -> bool:
    """A leg with an `endview.json` beside it (and no `nofade`) dissolves into the next leg: they share their camera there."""
    leg = _RESIDENTIAL_LEG_RE.search(Path(source).name)
    return bool(leg) and (Path(source).parent / f"{leg.group(0)}endview.json").exists() and not (Path(source).parent / f"{leg.group(0)}nofade").exists()


def _legs_sequence(leg_order: list, legs_by_number: dict, attractions_by_idx: dict, waypoint_ids) -> list:
    """The legs scene's clips in play order: per leg (in travel order) its pieces, each followed by the attraction clip
    of the waypoint it walks toward. This is the one place the legs plan reads file names and sidecars."""
    ordered: list[_Step] = []
    placed: set[int] = set()
    arrived: set[int] = set()

    def add_attraction(wp_idx: int) -> None:
        if wp_idx in placed:
            return
        placed.add(wp_idx)
        for source, burned in attractions_by_idx.get(wp_idx, []):
            ordered.append(_Step("attraction", source, burned, wp_idx, False))

    for leg_num in leg_order:
        start_pos = leg_num - 1
        pieces = legs_by_number[leg_num]
        targets = [_piece_target(source, waypoint_ids) for source, _ in pieces]
        # start_pos -1: the separate start point's leg, which has no attraction (key -1 holds unmatched clips).
        if start_pos >= 0 and (start_pos not in arrived or all(t is None for t in targets)):
            add_attraction(start_pos)
        if targets[-1] is not None:
            # Stop-bys the leg passes without a piece of their own come before
            # it, so the leg is still followed directly by its destination's video.
            for skipped in range(start_pos + 1, targets[-1]):
                if skipped not in targets:  # a piece's own target follows that piece
                    add_attraction(skipped)
        for (source, burned), target in zip(pieces, targets):
            ordered.append(_Step("route", source, burned, leg_num, _dissolves_into_next(source)))
            if target is not None:
                arrived.add(target)
                add_attraction(target)

    for wp_idx in attractions_by_idx:
        add_attraction(wp_idx)
    return ordered


class _ClipAudio:
    """Finds the narration audio and subtitle file that belong to a clip, from its file name."""

    def __init__(
        self, audio_paths: list, subtitle_paths: list, attraction_audio_paths: list,
        attraction_subtitle_paths: list, leg_narration_splits: dict, subtitles_dir,
    ):
        self.audio_paths = audio_paths
        self.subtitle_paths = subtitle_paths
        self.attraction_audio_paths = attraction_audio_paths
        self.attraction_subtitle_paths = attraction_subtitle_paths
        self.leg_narration_splits = leg_narration_splits
        self.subtitles_dir = subtitles_dir

    def for_leg(self, leg: int, stem: str) -> tuple[Optional[str], Optional[str]]:
        if leg < 0:  # a route file with no leg number
            return None, None
        # 1-based leg number; audio_paths/subtitle_paths are 0-based (00 = the separate start point's leg).
        idx = leg - 1
        # A leg cut into multiple pieces (connectToRoute stop-by mid-leg
        # pause) has each piece's own TARGET waypoint's narration resolved
        # by leg_pieces.compute_leg_narration_splits, keyed by that piece's
        # own (possibly narration-padded) stem — source_name here already
        # reflects that padding, since pipeline.py replaces video_paths
        # with the padded result before this function ever sees it.
        split = self.leg_narration_splits.get(stem)
        if split is not None:
            return split
        if not (0 <= idx < len(self.audio_paths)):
            return None, None
        audio_path = self.audio_paths[idx]
        subtitle_path = (
            self.subtitle_paths[idx]
            if idx < len(self.subtitle_paths) and self.subtitle_paths[idx]
            else _find_subtitle(audio_path, self.subtitles_dir)
        )
        return audio_path, subtitle_path

    def for_attraction(self, idx: int) -> tuple[Optional[str], Optional[str]]:
        # [NOTE] [Core] Attraction clips index audio/subtitles directly by
        # the waypoint index (not a running counter), since attraction videos
        # aren't necessarily produced in waypoint order. Reads attraction_audio_paths/
        # attraction_subtitle_paths (the clip's OWN attractionNarration-
        # only audio — see audio_step.generate_attraction_audio_for_waypoint),
        # NOT the combined arrival+attraction audio_paths/subtitle_paths
        # above, which belong to the residential leg's own narration.
        if idx < 0:  # an attraction file with no waypoint number
            return None, None
        if not (idx < len(self.attraction_audio_paths)) or not self.attraction_audio_paths[idx]:
            return None, None
        audio_path = self.attraction_audio_paths[idx]
        subtitle_path = (
            self.attraction_subtitle_paths[idx]
            if idx < len(self.attraction_subtitle_paths) and self.attraction_subtitle_paths[idx]
            else _find_subtitle(audio_path, self.subtitles_dir)
        )
        return audio_path, subtitle_path


def _voice_over_intro_cues(overview_subtitle_path: Optional[str], overview_voice_start: float, intro_pair) -> dict:
    """The overview voice starting on the intro (`overview_voice_start` seconds in): its captions go on
    whichever of the two clips they fall in (one across the cut is split in two)."""
    intro_len = _clip_length(intro_pair[1], None, 0.0)
    voice_cues: dict = {"intro": [], "overview": []}
    for cue in _read_srt(overview_subtitle_path):
        start, end = cue["start"] + overview_voice_start, cue["end"] + overview_voice_start
        if start < intro_len:
            voice_cues["intro"].append({**cue, "start": start, "end": min(end, intro_len)})
        if end > intro_len:
            voice_cues["overview"].append(
                {**cue, "start": max(start, intro_len) - intro_len, "end": end - intro_len}
            )
    return voice_cues


def _cues_within_clip(source_cues: list, audio_offset: float, length: float) -> list:
    """Cues relative to the clip (narration offset applied), not burned in."""
    clip_cues = []
    for cue in source_cues:
        start = min(cue["start"] + audio_offset, length)
        end = min(cue["end"] + audio_offset, length)
        if end - start >= 0.05:
            clip_cues.append({"start": round(start, 3), "end": round(end, 3), "text": cue["text"]})
    return clip_cues


class _TrackBuilder:
    """Builds one timeline track (clip, its narration, captions and text items) from an ordered clip."""

    def __init__(
        self, project_dir: str, subtitles_dir, audio: _ClipAudio, run_waypoints: list, intro_pair, has_overview: bool,
        overview_audio_path: Optional[str], overview_subtitle_path: Optional[str], intro_audio_path: Optional[str],
        intro_subtitle_path: Optional[str], overview_audio_offset: float, overview_voice_start: Optional[float],
        intro_text, outro_text, place_label_look, photo_credit_look,
    ):
        self.project_dir = project_dir
        self.subtitles_dir = subtitles_dir
        self.audio = audio
        self.run_waypoints = run_waypoints
        self.intro_pair = intro_pair
        self.overview_audio_path = overview_audio_path
        self.overview_subtitle_path = overview_subtitle_path
        self.intro_audio_path = intro_audio_path
        self.intro_subtitle_path = intro_subtitle_path
        self.overview_audio_offset = overview_audio_offset
        self.overview_voice_start = overview_voice_start
        self.intro_text = intro_text
        self.outro_text = outro_text
        self.place_label_look = place_label_look
        self.photo_credit_look = photo_credit_look
        # The overview voice starting on the intro (overview_voice_start seconds in): it is placed at that
        # timeline time, and its captions go on whichever of the two clips they fall in.
        self.voice_over_intro = bool(
            overview_voice_start is not None and intro_pair and has_overview and overview_audio_path
        )
        self.voice_cues = (
            _voice_over_intro_cues(overview_subtitle_path, overview_voice_start, intro_pair)
            if self.voice_over_intro else {}
        )

    def _finale_audio(self, source_or_name: str) -> tuple[Optional[str], Optional[str]]:
        """The finale's narration (settings.finale_narration), when the clip was made with it (a timing sidecar)."""
        from services.vdoprocessing.cliptiming import timing_sidecar_path

        from .audio_step import FINALE_NARRATION_FILENAME
        from .helpers import project_audio_dir

        voice = Path(project_audio_dir(self.project_dir)) / FINALE_NARRATION_FILENAME
        voiced = voice.exists() and Path(timing_sidecar_path(str(source_or_name))).exists()
        srt = Path(self.subtitles_dir) / f"{voice.stem}.srt"
        return (str(voice) if voiced else None, str(srt) if voiced and srt.exists() else None)

    def _audio_for(self, kind: str, source_name: str, source_or_name: str, index: Optional[int]) -> tuple[Optional[str], Optional[str]]:
        if source_name == tuning.FINALE_OUTPUT_FILENAME:
            return self._finale_audio(source_or_name)
        if kind == "route":
            return self.audio.for_leg(index, Path(source_or_name).stem) if index is not None else (None, None)
        if kind == "overview":
            # No per-clip index to look up (there's exactly one overview
            # clip) — its narration audio is already muxed directly into
            # the video by render_step.py, this is just recorded here for
            # the editor UI, same as every other track's audio_path.
            return self.overview_audio_path, self.overview_subtitle_path
        return self.audio.for_attraction(index) if index is not None else (None, None)

    @staticmethod
    def _footage_sound(kind: str, source_or_name: str) -> Optional[str]:
        """The user's own footage keeps its sound beside the clip when they asked for it."""
        if kind != "attraction":
            return None
        from services.vdoprocessing.user_videos import original_sound_path

        sidecar = original_sound_path(str(source_or_name))
        return _resolve(str(sidecar)) if sidecar.exists() else None

    def _outro_title_item(self, length: float, has_previous: bool) -> dict:
        """The outro's title rides on the text track, until its logo end card starts."""
        outro_text = self.outro_text
        shown = {k: v for k, v in outro_text.items() if k != "trim_end"}
        end = max(0.5, length - float(outro_text.get("trim_end") or 0.0))
        # Starts with the outro, its box fading in with the dissolve (below) instead of popping up over the
        # previous clip's held last frame; as the last cards go under it, it wipes away top -> bottom.
        if has_previous and isinstance(shown.get("box"), dict):
            shown["box"] = {**shown["box"], "fade_in": tuning.ENDING_FADE_SECONDS}
        if not shown.get("burned_in"):  # a burned-in title (scrapbook) goes under the logo doors with the video
            shown["wipe_out"] = min(tuning.OUTRO_TITLE_WIPE_SECONDS, end / 2)
        return {"start": 0.0, "end": round(end, 3), **shown}

    def _attraction_text_items(self, source_or_name: str, index: int, length: float, audio_path: Optional[str]) -> list:
        """An attraction's place name (when its clip was finalized without it) and its photo credits. A themed
        project's name item carries its card's picture (hudtheme/clip_card.py)."""
        from services.vdoprocessing.place_label import place_text_item, unburned_place_label

        items = []
        place = unburned_place_label(source_or_name)
        if place:
            from services.hudtheme import clip_card
            from services.vdoprocessing.vdoexporter import VideoExporter

            card = clip_card.place_picture(
                self.project_dir, place, clip_card.stop_glyph(self.run_waypoints, index),
                VideoExporter._video_size(Path(source_or_name)) or (1920, 1080))
            if card != {}:  # {}: the project's layout hides it
                items.append({"start": 0.0, "end": round(length, 3), **place_text_item(place, self.place_label_look),
                              **({"picture": card} if card else {})})
        items.extend(_TrackBuilder._stop_banner_items(self, source_or_name, index, length))  # unbound: tests call this with a namespace
        from services.vdoprocessing.photo_credit import credit_items

        if 0 <= index < len(self.run_waypoints):
            from .audio_step import read_photo_cuts

            cuts = read_photo_cuts(audio_path) if audio_path else None
            items.extend(credit_items(self.run_waypoints[index], length, self.photo_credit_look, cuts))
        return items

    def _stop_banner_items(self, source_or_name: str, index: int, length: float) -> list:
        """The user-made banners meant for attraction clips, as picture text items over the whole clip (the exporter lays
        them over the frame, so they work with or without the page layout)."""
        from services.hudtheme import cards, clip_card, model
        from services.vdoprocessing.vdoexporter import VideoExporter

        wp = self.run_waypoints[index] if 0 <= index < len(self.run_waypoints) else {}
        images = [p for p in (wp.get("images") or []) if isinstance(p, str) and p] if isinstance(wp.get("images"), list) else []
        photo = next((str(Path(self.project_dir) / p) for p in images[:1]), None)
        items = []
        for b in clip_card.banner_pictures(
                self.project_dir, clip_card.stop_glyph(self.run_waypoints, index), str(wp.get("routeMode") or "walking"), photo,
                VideoExporter._video_size(Path(source_or_name)) or (1920, 1080), cards.waypoint_texts(wp, self.run_waypoints[index - 1] if 0 < index <= len(self.run_waypoints) else None), model.wp_kind(wp)):
            text = f"banner:{b['name']}"  # the picture stands for these words (exporter.split_card_texts)
            items.append({"start": 0.0, "end": round(length, 3), "kind": "banner", "title": {"text": text},
                          "subtitle": {"text": ""},
                          "picture": {"path": b["path"], "x": b["x"], "y": b["y"], "width": b["width"], "height": b["height"],
                                      "text": text, **({"anim": b["anim"]} if b["anim"] != "none" else {})}})
        return items

    def _text_items(
        self, kind: str, source_or_name: str, source_name: str, length: float, audio_path: Optional[str],
        is_intro: bool, has_previous: bool, index: Optional[int],
    ) -> list:
        clip_texts = []
        # The intro's text items ride on the text track: over the whole intro unless an item has its own times.
        if self.intro_text and is_intro:
            for item in self.intro_text if isinstance(self.intro_text, list) else [self.intro_text]:
                clip_texts.append({"start": 0.0, **item, "end": round(min(float(item.get("end", length)), length), 3)})
        if self.outro_text and source_name == tuning.OUTRO_OUTPUT_FILENAME:
            clip_texts.append(self._outro_title_item(length, has_previous))
        if kind == "attraction":
            clip_texts.extend(self._attraction_text_items(source_or_name, -1 if index is None else index, length, audio_path))
        return clip_texts

    def clip(self, kind: str, source_or_name: str, burned: str, has_previous: bool, index: Optional[int] = None) -> Clip:
        """The clip with everything worked out from its file name and the files beside it (cues and texts relative to it).
        `index`: a leg's number or an attraction's waypoint, from the legs plan (`_legs_sequence`); None for the other scenes."""
        source_name = Path(source_or_name).name
        is_intro = source_name == tuning.INTRO_OUTPUT_FILENAME
        audio_path, subtitle_path = self._audio_for(kind, source_name, source_or_name, index)

        # The user's own footage keeps its sound beside the clip when they asked for it.
        extra_audio, extra_volume = self._footage_sound(kind, source_or_name), 0.5

        # Seconds the narration starts into the clip (a leg's opening
        # before the walker moves) - applied at export; 0 otherwise.
        audio_offset = read_audio_offset(source_or_name) if audio_path and kind == "route" else 0.0
        # The opening narration's own file plays on the intro; the overview's own voice starts a little in.
        if is_intro and self.intro_audio_path:
            audio_path, subtitle_path = self.intro_audio_path, self.intro_subtitle_path
            audio_offset = tuning.INTRO_VOICE_LEAD_SECONDS
        elif kind == "overview" and audio_path and self.overview_audio_offset:
            audio_offset = self.overview_audio_offset
            if self.intro_audio_path and not self.intro_pair:  # no intro clip: the opening plays at the overview's start
                extra_audio, extra_volume = _resolve(self.intro_audio_path), 1.0
        free_voice = self.voice_over_intro and kind == "overview"
        length = _clip_length(burned, None if free_voice else audio_path, audio_offset)
        if self.voice_over_intro and (is_intro or free_voice):
            source_cues = self.voice_cues["intro" if is_intro else "overview"]
        else:
            source_cues = _read_srt(subtitle_path)
        clip_cues = _cues_within_clip(source_cues, audio_offset, length)
        clip_texts = self._text_items(kind, source_or_name, source_name, length, audio_path, is_intro, has_previous, index)

        return Clip(
            path=burned, kind=kind, duration=length, audio_path=audio_path, audio_offset=audio_offset,
            subtitle_path=subtitle_path, subtitles=clip_cues, texts=clip_texts, extra_audio_path=extra_audio,
            extra_audio_volume=extra_volume if extra_audio else None,
            # Timeline seconds the narration starts at, wherever the clip is
            # (render_from_timeline mixes it in as unlinked_audio).
            audio_start=round(self.overview_voice_start, 3) if free_voice else None,
        )


def _leg_dissolves(clips: list, steps: list, seconds: float) -> None:
    """Sets the dissolve between two legs joined at a return stop. Never between a leg and an attraction clip: the leg
    ends on the clip's own first frame (route2vdo.py). Two legs joined at a return stop share their camera there
    (pedestrian.py `end_view_path`): the dissolve only swaps the route lines and cards over the same map."""
    if seconds > 0:
        for k in range(len(clips) - 1):
            if steps[k].kind == "route" and steps[k + 1].kind == "route" and steps[k].dissolves:
                clips[k].fade_into_next_seconds = seconds


def _scene_builder(project_dir: str, narration: dict) -> tuple:
    """The track builder for one scene from what the earlier stages made (`legs_clips` lists the keys), and the waypoints."""
    subtitles_dir = project_subtitle_dir(project_dir)
    waypoints = narration.get("waypoints")
    waypoints = _read_waypoints(project_dir) if waypoints is None else waypoints
    audio = _ClipAudio(
        narration.get("audio_paths") or [], narration.get("subtitle_paths") or [],
        narration.get("attraction_audio_paths") or [], narration.get("attraction_subtitle_paths") or [],
        narration.get("leg_narration_splits") or {}, subtitles_dir,
    )
    intro = narration.get("intro_path")
    builder = _TrackBuilder(
        project_dir, subtitles_dir, audio, waypoints, (intro, intro) if intro else None, True,
        narration.get("overview_audio_path"), narration.get("overview_subtitle_path"),
        narration.get("intro_audio_path"), narration.get("intro_subtitle_path"),
        narration.get("overview_audio_offset") or 0.0, narration.get("overview_voice_start"),
        narration.get("intro_text"), narration.get("outro_text"),
        narration.get("place_label_look"), narration.get("photo_credit_look"),
    )
    return builder, waypoints


def scene_clips(scene: str, project_dir: str, path: Optional[str], narration: dict) -> list:
    """The finished `Clip` of the intro, overview, finale or outro scene (none when `path` is None): its narration,
    captions and texts worked out. The overview voice that starts on the intro is shared by two scenes: both read the
    same `overview_voice_start`, `overview_audio_path`, `overview_subtitle_path` and the intro's `intro_path` from
    `narration`, so each takes the captions that fall in its own clip. What the clip dissolves into belongs to the
    runner (the next scene). An outro that ends up first in the video has no clip before it to dissolve from: the
    runner clears the `fade_in` of its title box then (`has_previous` is assumed here).
    shortcut: the kind and the name-based sidecars are read from the file names."""
    if not path:
        return []
    builder, _ = _scene_builder(project_dir, narration)
    kind = "overview" if scene == scene_list.OVERVIEW else "route"
    clip = builder.clip(kind, path, path, scene != scene_list.INTRO)
    clip.scene = scene
    return [clip]


def legs_clips(project_dir: str, leg_paths: list, narration: dict) -> list:
    """The legs scene's finished `Clip`s: every leg piece with each attraction clip placed beside the leg that arrives at
    it, their narration, captions and texts worked out, and the dissolves between legs. What the last clip dissolves
    into (the outro) belongs to the next scene, so the runner sets it.

    `narration` is what the earlier stages made: `attraction_videos`, `audio_paths`, `subtitle_paths`,
    `attraction_audio_paths`, `attraction_subtitle_paths`, `leg_narration_splits`, `waypoints` (as the run started),
    `dissolve_seconds`, `place_label_look`, `photo_credit_look`, and for `scene_clips` also `intro_path`, `intro_audio_path`,
    `intro_subtitle_path`, `intro_text`, `outro_text`, `overview_audio_path`, `overview_subtitle_path`,
    `overview_audio_offset`, `overview_voice_start`; all optional.
    shortcut: the clips are still found by file name (`_group_route_clips`,
    `_legs_sequence`); a leg that hands its own order and narration to the scene comes later
    (docs/superpowers/plans/2026-12-09-clip-runner.md)."""
    builder, waypoints = _scene_builder(project_dir, narration)
    _, _, legs_by_number, leg_order = _group_route_clips([(p, p) for p in leg_paths])
    attractions = _attractions_by_waypoint([(p, p) for p in narration.get("attraction_videos") or []], _unvisited_stopbys(waypoints))
    ordered = _legs_sequence(leg_order, legs_by_number, attractions, _waypoint_ids(project_dir, waypoints))
    clips = [builder.clip(step.kind, step.source, step.burned, bool(i), step.index) for i, step in enumerate(ordered)]
    _leg_dissolves(clips, ordered, float(narration.get("dissolve_seconds") or 0.0))
    for clip in clips:
        clip.scene = scene_list.LEGS
    return clips


def _track(order: int, clip: Clip) -> dict:
    """One clip as its timeline.json entry; a dissolve is recorded only where there is one."""
    track = {
        "order": order,
        "extra_audio_path": clip.extra_audio_path,
        "extra_audio_volume": clip.extra_audio_volume,
        "clip_name": Path(clip.path).stem,
        "file_path": _resolve(clip.path),
        "duration": round(clip.duration, 3),
        "audio_path": _resolve(clip.audio_path),
        "audio_offset": clip.audio_offset,
        "subtitle_path": _resolve(clip.subtitle_path),
        "subtitles": clip.subtitles,
        **({"texts": clip.texts} if clip.texts else {}),
        **({"audio_start": clip.audio_start} if clip.audio_start is not None else {}),
    }
    if clip.fade_into_next_seconds:
        track["fade_into_next_seconds"] = clip.fade_into_next_seconds
    if clip.scene:  # last, so a timeline without it is unchanged
        track["scene"] = clip.scene
    return track


def _saved_editor_state(path: Path) -> dict:
    """The editor's state in the timeline.json about to be replaced: the app merges the user's edits into the new tracks."""
    try:
        editor = json.loads(path.read_text(encoding="utf-8")).get("editor")
    except (OSError, ValueError, AttributeError):
        return {}
    return {"editor": editor, "editor_stale": True} if editor else {}


def build_timeline_from_clips(clips: list, project_dir: str = ".", timeline_path: Optional[str] = None) -> str:
    """Writes timeline.json for clips in play order: each clip's captions and texts are shifted to where it starts."""
    tracks, all_cues, all_texts = [], [], []
    clip_start = 0.0
    for order, clip in enumerate(clips):
        tracks.append(_track(order, clip))
        all_cues.extend(
            {"start": round(clip_start + c["start"], 3), "end": round(clip_start + c["end"], 3), "text": c["text"]}
            for c in clip.subtitles
        )
        all_texts.extend(
            {**x, "start": round(clip_start + x["start"], 3), "end": round(clip_start + x["end"], 3)}
            for x in clip.texts
        )
        clip_start += clip.duration

    # Whole-video cues for the editor/exporter, burned at export (render_timeline).
    timeline_data = {
        "total_duration_seconds": round(clip_start, 3),
        "video_tracks": tracks,
        "subtitles": all_cues,
        "texts": all_texts,
        "burn_subtitles": True,
    }

    output_path = Path(timeline_path) if timeline_path else Path(project_dir) / "timeline.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    timeline_data.update(_saved_editor_state(output_path))
    write_json_atomic(output_path, timeline_data)

    logger.info("Step 6 complete: timeline written to %s (%d clip(s)).", output_path, len(tracks))
    return str(output_path)
