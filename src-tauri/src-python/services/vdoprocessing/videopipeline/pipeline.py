# Notes: .agents/pymap/services/vdoprocessing/videopipeline/pipeline.md
"""Orchestration entry points: the master pipeline, NLE fast re-render, and step-duration estimates."""

import copy
import json
import os
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import List, NamedTuple, Optional

from services import render_timings, tuning
from services.render_pieces import pieces, wrong_guesses
from services.config.job_config import JobConfigManager
from services.config.upscaled_images import upscale_enabled
from services.ollama_memory import unload_ollama_models
from services.projectfiles import export_cache_dir
from services.logger.progress import tracker, warn_user
from services.localization.overview_script import overview_style
from services.vdoprocessing import clean_audio
from services.vdoprocessing.stopby_visits import set_visit_all_stopbys
from services.vdoprocessing.storyboard import of as storyboard_of
from services.vdoprocessing.vdoexporter import VideoExporter, sweep_stale_temp_files

from .audio_step import apply_cued_scripts, generate_audio, require_some_voice, set_route_only_legs, stop_tts_server
from .gps_step import process_gps
from .helpers import (
    attraction_videos_enabled,
    logger,
    project_export_dir,
    project_subtitle_dir,
    project_video_dir,
    skip_rich_media,
)
from services.addon_sdk import SceneContext
from .intro_step import intro_text_items, place_overview_voice
from .scene_list import FINALE, INTRO, LEGS, OUTRO, OVERVIEW, SUB_COURSE, scenes_of
from .scenes import (
    AttractionsScene, FinaleScene, IntroScene, OutroScene, OverviewScene, SubCourseScene, builtin_scene, first_path)
from .scenes import run as run_scene
from .narration_step import add_default_cues, add_overview_cues, record_cue_times
from .runner import build as build_runner_timeline, in_order
from .outro_step import outro_text_item
from .subtitle_step import (
    build_attraction_subtitles,
    build_finale_subtitle,
    build_overview_subtitle,
    build_subtitles,
)
from .sub_course_step import append_sub_course
from .timeline_step import scene_clips
from .upscale_step import upscale_waypoint_images


STAGES = (
    {"id": "gps", "label": "GPS track"},
    {"id": "narration", "label": "Narration audio"},
    {"id": "subtitles", "label": "Subtitles"},
    {"id": "photos", "label": "Photo upscale"},
    {"id": "attractions", "label": "Attraction videos"},
    {"id": "route", "label": "Route video"},
    {"id": "finish", "label": "Intro & outro"},
)
PIPELINE_STAGES = len(STAGES)


def _stop_gpu_servers() -> None:
    """Frees the RAM/VRAM the narration and diffusion servers still hold (and the script model Ollama keeps loaded)."""
    unload_ollama_models()
    stop_tts_server()
    from services.vdoprocessing.comfyui_i2v_client import ComfyUII2VClient

    ComfyUII2VClient.stop_server()


@dataclass(frozen=True)
class _Run:
    """What every stage of one run_full_pipeline call reads."""

    config_file_path: Path
    project_dir: Path
    job_config: JobConfigManager
    force: bool
    settings: dict
    fast_render: bool
    attractions_on: bool
    min_free_ram: Optional[float]
    use_cues: bool
    scenes: tuple  # the `use` ids of the project's scene list, in its order (scene_list.py)


class _Subtitles(NamedTuple):
    """The subtitle files stage 2b made (all empty/None when it was skipped)."""

    legs: list
    overview: Optional[str]
    intro: Optional[str]
    attractions: list


def _scene_context(run: _Run, **shared) -> SceneContext:
    """What a scene reads; the settings are read again, as an earlier stage may have changed them on disk."""
    return SceneContext(
        project_dir=run.project_dir, config_path=run.config_file_path,
        settings=JobConfigManager(run.config_file_path).get("settings", {}) or {}, force=run.force, shared=shared)


def _silent_audio_data() -> dict:
    """The narration data of a run with no voice (settings.skip_rich_media)."""
    return {
        "audio_durations": [], "audio_pauses": [], "audio_paths": [],
        "subtitle_paths": [], "attraction_audio_paths": [],
        "attraction_audio_durations": [], "overview_audio_path": None,
        "overview_audio_duration": 0.0, "overview_cue_times": {},
    }


def _generate_voice(run: _Run, cleaned_route: dict, waypoints: list) -> dict:
    """Stage 2: the narration of the overview, every leg and every attraction, and where the script's cues fall in it."""
    tracker.stage("Generating TTS narration...")
    tuning.ensure_free_ram("TTS narration", run.min_free_ram, relief=unload_ollama_models)
    set_route_only_legs(run.attractions_on)
    set_visit_all_stopbys(storyboard_of(overview_style(run.job_config.to_dict())).visit_all_stopbys)
    if run.fast_render:
        logger.info("Step 2: settings.skip_rich_media is on — skipping TTS.")
        return _silent_audio_data()

    config_path = str(run.config_file_path)
    add_default_cues(config_path)
    add_overview_cues(config_path)
    audio_data = generate_audio(cleaned_route, config_path, force=run.force)
    require_some_voice(waypoints, audio_data)
    # Where each cue falls in the real audio; render_step sizes each walk from it.
    if run.use_cues:
        record_cue_times(config_path, audio_data)

    tracker.show("Stopping TTS server...")
    stop_tts_server()
    return audio_data


def _generate_subtitles(run: _Run, waypoints: list, audio_data: dict) -> _Subtitles:
    if run.fast_render:
        tracker.stage("Skipping subtitles (settings.skip_rich_media is on)...")
        logger.info("Step 2b: settings.skip_rich_media is on — skipping subtitles.")
        return _Subtitles([], None, None, [])

    tracker.stage("Generating subtitles...")
    subtitle_dir = str(project_subtitle_dir(run.project_dir))
    apply_cued_scripts(waypoints, run.project_dir)
    legs = build_subtitles(waypoints, audio_data.get("audio_paths", []), subtitle_dir, force=run.force)
    # Re-read: TTS restores overview_narration on disk after job_config was loaded.
    overview = build_overview_subtitle(
        JobConfigManager(run.config_file_path).data,
        audio_data.get("overview_audio_path"),
        subtitle_dir,
        force=run.force,
        script=audio_data.get("overview_text"),
    )
    intro_voice_data = audio_data.get("intro_voice") or {}
    intro = build_overview_subtitle(
        JobConfigManager(run.config_file_path).data, intro_voice_data.get("audio_path"), subtitle_dir,
        force=run.force, script=intro_voice_data.get("text"),
    ) if intro_voice_data else None
    attractions = build_attraction_subtitles(
        waypoints, audio_data.get("attraction_audio_paths", []), subtitle_dir, force=run.force,
    )
    build_finale_subtitle(JobConfigManager(run.config_file_path).data, run.project_dir, subtitle_dir)
    return _Subtitles(legs, overview, intro, attractions)


def _upscale_photos(run: _Run) -> None:
    if not upscale_enabled(run.settings):
        tracker.stage("Skipping photo upscale...")
        logger.info("Step 2c: photo upscale is off (upscale_popup_images / skip_rich_media).")
        return
    tracker.stage("Upscaling waypoint photos...")
    tuning.ensure_free_ram("photo upscale", run.min_free_ram, relief=stop_tts_server)
    upscale_waypoint_images(str(run.config_file_path), force=run.force)
    JobConfigManager(run.config_file_path)
    if not run.attractions_on or tuning.ATTRACTION_CLIP_IN_CHILD:
        from services.vdoprocessing.comfyui_i2v_client import ComfyUII2VClient
        ComfyUII2VClient.stop_server()


def _generate_attraction_clips(run: _Run, audio_data: dict) -> list:
    if not run.attractions_on:
        tracker.stage("Skipping attraction videos (disabled for this project)...")
        logger.info(
            "Step 3: attraction videos are off (enable_attraction_videos / skip_rich_media) — skipping "
            "attraction video generation."
        )
        return []

    tracker.stage("Generating attraction videos...")
    tuning.ensure_free_ram("attraction videos", run.min_free_ram, relief=stop_tts_server)
    attraction_videos = [c.path for c in run_scene(AttractionsScene(), _scene_context(run, attractions=dict(
        audio_durations=audio_data.get("attraction_audio_durations"),
        audio_paths=audio_data.get("attraction_audio_paths"),
    )))]

    from services.vdoprocessing.comfyui_i2v_client import ComfyUII2VClient
    ComfyUII2VClient.stop_server()

    tracker.show("Cooling down GPU before video rendering...")
    time.sleep(tuning.GPU_STAGE_COOLDOWN_SECONDS)
    return attraction_videos


def _narration(run: _Run, audio_data: dict, subtitles: _Subtitles, voice: dict, waypoints: list, attraction_videos: list) -> dict:
    # No overview in the list: its voice, which can start on the intro, and its captions must not appear anywhere.
    overview = OVERVIEW in run.scenes
    return {
        "audio_paths": audio_data.get("audio_paths"), "subtitle_paths": subtitles.legs,
        "attraction_audio_paths": audio_data.get("attraction_audio_paths"), "attraction_subtitle_paths": subtitles.attractions,
        "attraction_videos": attraction_videos, "waypoints": waypoints,
        # settings.attraction_fade_seconds: the dissolve between two legs joined at a return stop (0 = hard cut).
        "dissolve_seconds": float(run.settings.get("attraction_fade_seconds", 0.8)),
        "place_label_look": run.settings.get("place_label_look"), "photo_credit_look": run.settings.get("photo_credit_look"),
        "overview_audio_path": audio_data.get("overview_audio_path") if overview else None,
        "overview_subtitle_path": subtitles.overview if overview else None,
        "overview_audio_offset": voice["overview_lead"], "overview_voice_start": voice["voice_start"] if overview else None,
        "intro_path": voice["intro_path"], "intro_audio_path": (voice["intro_voice"] or {}).get("audio_path"),
        "intro_subtitle_path": subtitles.intro if voice["intro_path"] else None,
    }


def _render_route_stage(
    run: _Run, cleaned_route: dict, waypoints: list, audio_data: dict, subtitles: _Subtitles,
    attraction_videos: list, route_video_dir: str,
) -> tuple:
    config_path = str(run.config_file_path)
    tracker.stage("Rendering overview & residential video...")
    # The overview voice starts on the intro: its opening (up to {start}) plays over the intro.
    tracker.show("Building intro clip...")
    voice = place_overview_voice(
        run.settings, audio_data, run.use_cues,
        lambda seconds, cues: first_path(run_scene(IntroScene(), _scene_context(
            run, seconds=seconds, cue_times=cues, attraction_videos=attraction_videos))) if INTRO in run.scenes else None,
    )

    tuning.ensure_free_ram("video rendering", run.min_free_ram, relief=_stop_gpu_servers)
    narration = _narration(run, audio_data, subtitles, voice, waypoints, attraction_videos)
    ctx = _scene_context(run, narration=narration, route=dict(
        cleaned_route=cleaned_route,
        project_config_path=config_path,
        output_video_dir=route_video_dir,
        audio_durations=audio_data.get("audio_durations"),
        audio_pauses=audio_data.get("audio_pauses"),
        overview_audio_duration=voice["overview_audio"],
        overview_cue_times=voice["overview_cues"],
        force=run.force,
    ))
    clips = {OVERVIEW: run_scene(OverviewScene(), ctx), LEGS: run_scene(builtin_scene("legs"), ctx)}
    # The sub course (job_config sub_course) runs inside this stage, so the stage count stays the same.
    if SUB_COURSE in run.scenes:
        run_scene(SubCourseScene(), ctx)
    sub_timeline = ctx.shared.get("sub_timeline")
    return voice, narration, clips, sub_timeline


def _finish_timeline(run: _Run, narration: dict, voice: dict, clips: dict, sub_timeline) -> tuple:
    config_path = str(run.config_file_path)
    intro_path, intro_seconds, intro_cues = voice["intro_path"], voice["intro_seconds"], voice["intro_cues"]

    tracker.stage("Building intro/outro clips...")
    if intro_path:
        narration["intro_text"] = intro_text_items(config_path, duration_sec=intro_seconds, cue_times=intro_cues)
        clips[INTRO] = scene_clips(INTRO, str(run.project_dir), intro_path, narration)
    outro_path = first_path(run_scene(OutroScene(), _scene_context(run))) if OUTRO in run.scenes else None
    # The last stop's photo shrinks onto its pin and the camera pulls back to the whole route, then the outro.
    finale_path = first_path(run_scene(FinaleScene(), _scene_context(run))) if outro_path and FINALE in run.scenes else None
    if outro_path:
        narration["outro_text"] = outro_text_item(config_path)
        clips[OUTRO] = scene_clips(OUTRO, str(run.project_dir), outro_path, narration)
        clips[FINALE] = scene_clips(FINALE, str(run.project_dir), finale_path, narration)

    final_videos = [clip.path for clip in in_order(clips, run.scenes)]  # subtitles are burned once, onto the whole video, at export
    timeline_path = build_runner_timeline(clips, run.scenes, str(run.project_dir))
    append_sub_course(timeline_path, sub_timeline, config_path)
    return final_videos, timeline_path


def run_full_pipeline(
    raw_source_path: str,
    output_video_dir: Optional[str] = None,
    force_regenerate: bool = False,
) -> dict:
    source_path = Path(raw_source_path)
    project_dir = source_path.parent
    config_file_path = project_dir / "job_config.json"
    expected = _expected_pieces(config_file_path, force_regenerate)
    job_config = JobConfigManager(config_file_path)

    if not output_video_dir:
        base_path = Path(job_config.get("directory_path", project_dir))
        output_video_dir = str(project_video_dir(base_path).resolve())

    route_video_dir = str(Path(output_video_dir) / "route")
    sweep_stale_temp_files(output_video_dir, recursive=True)

    # A bad scene list stops the run here, before any work is done.
    from services.config.sub_course import sub_config

    scenes = scenes_of(job_config.to_dict(), sub_config(job_config.to_dict(), project_dir) is not None)

    waypoints = job_config.get("waypoints", [])
    min_free_ram = job_config.get("settings", {}).get("min_free_ram_gb")

    render_timings.begin_run()
    recorder = render_timings.StageRecorder([stage["id"] for stage in STAGES])
    tracker.on_stage = recorder.on_stage
    tracker.announce(list(STAGES))
    tracker.stage("Parsing GPS track...")
    cleaned_route = process_gps(raw_source_path)

    settings = job_config.get("settings", {})
    run = _Run(
        config_file_path=config_file_path, project_dir=project_dir, job_config=job_config,
        force=force_regenerate, settings=settings, fast_render=skip_rich_media(settings),
        attractions_on=attraction_videos_enabled(settings), min_free_ram=min_free_ram,
        use_cues=bool(settings.get("use_narration_cues", True)),
        scenes=tuple(entry["use"] for entry in scenes),
    )

    audio_data = _generate_voice(run, cleaned_route, waypoints)
    waypoints = copy.deepcopy(waypoints)
    subtitles = _generate_subtitles(run, waypoints, audio_data)
    _upscale_photos(run)
    attraction_videos = _generate_attraction_clips(run, audio_data)
    voice, narration, clips, sub_timeline = _render_route_stage(
        run, cleaned_route, waypoints, audio_data, subtitles, attraction_videos, route_video_dir
    )
    final_videos, timeline_path = _finish_timeline(run, narration, voice, clips, sub_timeline)
    from services.draft_timeline import forget_notes

    forget_notes(project_dir)
    recorder.finish()
    if expected is not None:
        wrong = wrong_guesses(expected, render_timings.made())
        logger.info("Estimate check: %s", "; ".join(wrong) or "every piece as predicted")
    tracker.on_stage = None
    tracker.clear()

    return {
        "video_paths": final_videos,
        "summary": cleaned_route.get("summary", {}),
        "timeline_path": timeline_path,
    }


def _expected_pieces(config_path: Path, force: bool) -> Optional[list]:
    """What the time estimate thinks this run makes, checked against it at the end."""
    try:
        found = pieces(str(config_path))
        return [replace(p, make=True) for p in found] if force else found
    except Exception:
        logger.info("Estimate check: could not predict this run.", exc_info=True)
        return None


def recover_narration_paths(timeline_data: dict) -> int:
    tracks = timeline_data.get("video_tracks", [])
    if any(t.get("audio_path") for t in tracks):
        return 0
    clips = (timeline_data.get("ui_state") or {}).get("clips") or []
    audio_track_ids = {
        t.get("id") for t in (timeline_data.get("ui_state") or {}).get("tracks", []) if t.get("type") == "audio"
    }
    voices = [
        c for c in clips
        if c.get("source") and c.get("type") == "audio"
        and (c.get("trackId") in audio_track_ids or c.get("audioRole") == "voice")
    ]
    start_of = {c.get("id"): c.get("startTime", 0.0) for c in clips}
    fixed = 0
    for track in tracks:
        start = start_of.get(track.get("clip_id"))
        if start is None:
            continue
        voice = next((v for v in voices if abs(v.get("startTime", 0.0) - start) < 0.05), None)
        if voice:
            track["audio_path"] = voice["source"]
            fixed += 1
    return fixed


def move_timed_narration(timeline_data: dict) -> int:
    moved = 0
    for track in timeline_data.get("video_tracks", []):
        if track.get("audio_start") is None or not track.get("audio_path"):
            continue
        if not track.get("muted"):
            timeline_data.setdefault("unlinked_audio", []).append({
                "path": track["audio_path"],
                "start": float(track["audio_start"]),
                "volume": float(track.get("volume", 1.0)),
            })
        track["audio_path"] = None
        track["audio_offset"] = 0.0
        moved += 1
    return moved


def _project_caption_style(project_dir: Path) -> dict:
    """Caption look from the project's settings (job_config.json beside timeline.json)."""
    config_path = project_dir / "job_config.json"
    if not config_path.exists():
        return {}
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            style = (json.load(f).get("settings") or {}).get("caption_style")
        return style if isinstance(style, dict) else {}
    except Exception as exc:  # a bad config must not block the export
        logger.warning("Caption style: could not read %s (%s); using the default.", config_path, exc)
        return {}


def _project_logo(project_dir: Path) -> Optional[dict]:
    """settings.logo from job_config.json beside timeline.json, for a timeline the app did not write one into."""
    try:
        config = json.loads((project_dir / "job_config.json").read_text(encoding="utf-8-sig"))
        logo = (config.get("settings") or {}).get("logo")
    except (OSError, ValueError, AttributeError):
        return None
    return logo if isinstance(logo, dict) else None


def _use_cleaned(sounds: List[dict], project_dir: Path) -> None:
    """Sounds with noise reduction play their cleaned copy; one that can't be made leaves the recording, with a warning."""
    paths = {}
    for item in sounds:
        path = item.get("path")
        if not item.get("clean") or not path or not Path(path).is_file():
            continue  # a missing file has its own warning
        if path not in paths:
            try:
                paths[path] = str(clean_audio.cleaned(project_dir, path))
            except Exception as error:
                logger.warning("Noise reduction of %s failed: %s", path, error)
                warn_user("noise", Path(path).name)
                paths[path] = path
        item["path"] = paths[path]


def render_from_timeline(
    timeline_json_path: str, output_video_path: Optional[str] = None
) -> str:
    """Reads an existing timeline.json file and instantly re-renders the master video."""
    timeline_path = Path(timeline_json_path)
    if not timeline_path.exists():
        raise FileNotFoundError(f"Timeline JSON not found: {timeline_path}")

    with open(timeline_path, "r", encoding="utf-8") as f:
        timeline_data = json.load(f)

    # The editor saves project-relative paths; resolve them against the project, not the cwd.
    project_dir = timeline_path.resolve().parent
    relinked = recover_narration_paths(timeline_data)
    if relinked:
        logger.info("NLE Engine: re-linked narration for %d clips from the editor state", relinked)
    for track in timeline_data.get("video_tracks", []):
        for key in ("file_path", "audio_path", "extra_audio_path"):
            if track.get(key) and not Path(track[key]).is_absolute():
                track[key] = str(project_dir / track[key])
    timeline_data.setdefault("burn_subtitles", True)  # the Export dialog may turn it off
    if "caption_style" not in timeline_data:
        timeline_data["caption_style"] = _project_caption_style(project_dir)
    if "logo" not in timeline_data:  # null means the app says there is none
        timeline_data["logo"] = _project_logo(project_dir)
    logo = timeline_data.get("logo")
    if isinstance(logo, dict) and logo.get("file") and not Path(logo["file"]).is_absolute():
        logo["file"] = str(project_dir / logo["file"])
    for item in timeline_data.get("texts") or []:
        picture = item.get("picture") or {}
        if picture.get("path") and not Path(picture["path"]).is_absolute():
            picture["path"] = str(project_dir / picture["path"])
    for item in timeline_data.get("overlays") or []:
        if item.get("path") and not Path(item["path"]).is_absolute():
            item["path"] = str(project_dir / item["path"])
    music = timeline_data.get("music") or []
    songs = music if isinstance(music, list) else [music]
    for item in [*(timeline_data.get("unlinked_audio") or []), *(timeline_data.get("sounds") or []), *songs]:
        if item.get("path") and not Path(item["path"]).is_absolute():
            item["path"] = str(project_dir / item["path"])
    _use_cleaned(timeline_data.get("sounds") or [], project_dir)
    move_timed_narration(timeline_data)

    if not output_video_path:
        export_dir = project_export_dir(project_dir)
        export_dir.mkdir(parents=True, exist_ok=True)
        output_video_path = str(export_dir / f"{project_dir.name}.mp4")

    used = [t.get("file_path") for t in timeline_data.get("video_tracks", [])]
    used += [o.get("path") for o in timeline_data.get("overlays") or []]
    target = os.path.normcase(os.path.abspath(output_video_path))
    if any(p and os.path.normcase(os.path.abspath(p)) == target for p in used):
        raise ValueError("The video can't be saved over one of the video's own clips. Choose another name.")

    print(f"NLE Engine: Re-rendering video from {timeline_path.name}...")
    logger.info("NLE Engine: Re-rendering video from %s...", timeline_path.name)

    last = [-1]

    def progress(pct: float) -> None:
        # Read by export_video in commands/render.rs, which forwards it to the app as "export-progress".
        if int(pct) != last[0]:
            last[0] = int(pct)
            print(f"EXPORT_PROGRESS {int(pct)}", file=sys.stderr, flush=True)

    with render_timings.piece("export", name="export") as timed:
        final_path = VideoExporter.concat_from_timeline(
            timeline_data=timeline_data, output_path=output_video_path,
            on_progress=progress, keep_dir=export_cache_dir(),
        )
        timed.video(final_path)

    print(f"Fast re-render complete  {final_path}")
    logger.info("NLE Engine: Fast re-render complete  %s", final_path)
    return final_path
