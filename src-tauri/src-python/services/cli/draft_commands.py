# Notes: .agents/pymap/services/draft_timeline.md
"""`make <job>`: one part of the draft timeline made on its own, answered with the timeline as it is now."""

import asyncio
import json
import time
from pathlib import Path
from typing import Any, Dict, Optional

from services.logger.progress import tracker as _tracker


def make(config_path: str, job: str, keep_server: bool = False, force: bool = False) -> Dict[str, Any]:
    """`force`: nothing kept from before is used again, but for locked voices and sentences."""
    from services import render_timings
    from services.draft_timeline import draft
    from services.vdoprocessing.videopipeline.audio_step import stop_tts_server

    if job == "idle":  # no voice follows after all
        stop_tts_server()
        return {"success": True, "parts": [], "jobs": []}
    started = time.time()
    kind, *rest = job.split(":")
    steps = {
        "voice": _voice, "walk": _walk, "record": _record, "clip": _clip, "photos": _photos, "intro": _intro,
        "overview": _overview, "ending": _ending, "outro": _outro, "sub_course": _sub_course,
    }
    if kind not in steps:
        raise ValueError(f"Unknown job '{job}'.")
    with render_timings.piece("stage", "job:script" if job == "voice:script" else f"job:{kind}") as around:
        if kind == "voice":
            try:
                _voice(config_path, rest[0], int(rest[1]) if len(rest) > 1 else None, force)
            finally:
                if not keep_server:
                    stop_tts_server()
        else:
            steps[kind](config_path, *(int(n) for n in rest), force)
        _tracker.clear()
        reply = draft(config_path)
        around.units = 1
        around.inside -= _since_start(started)
    return reply


def _since_start(moment: float) -> float:
    """How long this process had been running at `moment`: starting Python is part of what a job takes."""
    try:
        import psutil

        return max(0.0, moment - psutil.Process().create_time())
    except Exception:
        return 0.0


def _done(reply: Dict[str, Any], what: str) -> Dict[str, Any]:
    if not reply.get("success"):
        raise RuntimeError(reply.get("error") or f"{what} was not made.")
    return reply


def _voice(config_path: str, what: str, index: Optional[int], force: bool) -> None:
    """One narration file and its subtitles; the voice server is left running."""
    from services.vdoprocessing.videopipeline import audio_step as a
    from services.vdoprocessing.videopipeline import subtitle_step as s
    from services.vdoprocessing.videopipeline.helpers import project_subtitle_dir
    from services.vdoprocessing.videopipeline.narration_step import add_overview_cues
    from .tts_commands import _prepare

    if what == "script":
        return _script(config_path)
    if what == "overview":
        add_overview_cues(config_path)
    _settings, path, stops, folder, client, processor, words = _prepare(config_path, force=force)
    project, subtitles = json.loads(path.read_text(encoding="utf-8")), str(project_subtitle_dir(path.parent))
    shared = dict(pronunciation_dict=words, project_dir=path.parent, force=force)
    _tracker.show("Generating narration audio")
    if what == "overview":
        made = asyncio.run(a.generate_overview_audio(project, client, processor, folder, **shared))
        for piece in (made, (made or {}).get("intro")):
            if piece:
                s.build_overview_subtitle(project, piece["audio_path"], subtitles, script=piece["text"])
    elif what == "ending":
        made = asyncio.run(a._voice_piece(a.finale_script(project), a.FINALE_NARRATION_FILENAME, project, client, processor,
                                          folder, force, words, project_dir=path.parent))
        s.build_finale_subtitle(project, path.parent, subtitles)
    elif what == "leg":
        made = asyncio.run(a.generate_waypoint_audio(stops[index], index, client, processor, folder, **shared))
        if made:
            s.build_waypoint_subtitle(stops[index], index, made["audio_path"], subtitles)
    else:
        made = asyncio.run(a.generate_attraction_audio_for_waypoint(stops[index], index, client, processor, folder, **shared))
        if made:
            paths = [made["audio_path"] if i == index else None for i in range(len(stops))]
            s.build_attraction_subtitles(stops, paths, subtitles)
    if not made:
        raise RuntimeError("The voice was not made.")


def _script(config_path: str) -> None:
    from services.ollama_memory import unload_ollama_models
    from services.vdoprocessing.videopipeline.narration_step import ensure_overview_narration, needed_overview_script

    _tracker.show("Writing the overview script")
    ensure_overview_narration(config_path)
    unload_ollama_models()  # the voices need its memory
    if needed_overview_script(json.loads(Path(config_path).read_text(encoding="utf-8"))):
        raise RuntimeError("The overview script was not written. Check the AI settings and the internet connection.")


def _photos(config_path: str, force: bool) -> None:
    from services.vdoprocessing.comfyui_i2v_client import ComfyUII2VClient
    from services.vdoprocessing.videopipeline.upscale_step import upscale_waypoint_images

    try:
        upscale_waypoint_images(config_path, force=force)
    finally:
        ComfyUII2VClient.stop_server()


def _walk(config_path: str, number: int, force: bool) -> None:
    """The walk's live plan, as long as its voice is or will be; it plays instead of the video until that is recorded."""
    from services.draft_timeline import DRAFT, note_made, walk_folder
    from services.projectfiles import write_json_atomic
    from .gps_commands import _walk_key, test_residential_video

    key = _walk_key(Path(config_path), number)
    test_residential_video(config_path, leg_file=number, live_only=True)
    folder = walk_folder(Path(config_path).parent, number)
    if not (folder / "plan.json").is_file():
        raise RuntimeError(f"Walk {number} has no plan.")
    write_json_atomic(folder / DRAFT, {"key": key})
    if force:
        note_made(config_path, f"walk:{number}", "")  # its recording, if any, is of the walk before this one


def _record(config_path: str, number: int, _force: bool) -> None:
    from .gps_commands import test_residential_video

    _done(test_residential_video(config_path, leg_file=number, force=True), f"Walk {number}")


def _clip(config_path: str, index: int, force: bool) -> None:
    from .attraction_commands import test_attraction_finalize, test_attraction_video

    if _done(test_attraction_video(config_path, waypoint_index=index, force=force), "The photo clip").get("pending"):
        _done(test_attraction_finalize(config_path, waypoint_index=index), "The photo clip")


def _intro(config_path: str, _force: bool) -> None:
    from .intro_outro_commands import test_intro_video

    _done(test_intro_video(config_path), "The intro")


def _overview(config_path: str, _force: bool) -> None:
    from .gps_commands import test_overview_video

    _done(test_overview_video(config_path, force=True), "The overview")


def _ending(config_path: str, force: bool) -> None:
    from services.vdoprocessing.videopipeline.finale_step import render_finale_clip

    if not render_finale_clip(config_path, force=force):
        raise RuntimeError("The ending was not made.")


def _outro(config_path: str, force: bool) -> None:
    from .intro_outro_commands import test_outro_video

    _done(test_outro_video(config_path, force=force), "The outro")


def _sub_course(config_path: str, force: bool) -> None:
    from services.vdoprocessing.videopipeline.helpers import attraction_videos_enabled, skip_rich_media
    from services.vdoprocessing.videopipeline.sub_course_step import render_sub_course
    from .helpers import _apply_pipeline_settings

    settings = _apply_pipeline_settings(config_path)
    if not render_sub_course(config_path, force, attraction_videos_enabled(settings), skip_rich_media(settings)):
        raise RuntimeError("The sub course was not made.")
