# Notes: .agents/pymap/services/vdoprocessing/videopipeline/attraction_step.md

from pathlib import Path
from typing import Any, Dict, Optional

from services import render_timings, tuning
from services.logger.progress import tracker

from .helpers import attraction_output_filename, has_attraction_media, logger


def _resolve_attraction_prompt(waypoint: dict) -> list:
    from services.vdoprocessing.camera_pan import STILL_PRESET

    pans = waypoint.get("imagePans")
    if not isinstance(pans, list) or not pans:
        pans = waypoint.get("camera_pans") if isinstance(waypoint.get("camera_pans"), list) else []
    photos = len(waypoint.get("images") or waypoint.get("popup_image") or [])
    if photos:
        unset = STILL_PRESET if waypoint.get("isStopBy") else "panright"
        pans = [pans[i] if i < len(pans) and pans[i] else unset for i in range(photos)]
    if pans:
        return pans
    return [waypoint.get("label", "Beautiful Japanese scenery, high quality")]


def _resolve_attraction_ai(waypoint: dict) -> Optional[list]:
    flags = waypoint.get("imageAi")
    if not isinstance(flags, list) or not flags:
        return None
    photos = len(waypoint.get("images") or waypoint.get("popup_image") or [])
    return [bool(flags[i]) if i < len(flags) else False for i in range(photos)] or None


def needs_wan(waypoints: list) -> bool:
    from services import tuning
    from services.vdoprocessing.camera_pan import STILL_PRESET, is_addon, normalize_camera_pan
    from services.vdoprocessing.clips import package_missing

    if tuning.ATTRACTION_GENERATOR == "parallax":
        return False
    for wp in waypoints:
        if not isinstance(wp, dict) or not wp.get("popup_image") or no_attraction(wp):
            continue
        # A photo ticked for AI runs on ComfyUI whatever the project-wide setting says, so it has to start.
        ai = _resolve_attraction_ai(wp)
        # The stop's own footage replaces its first photos, which are then never animated.
        from services.vdoprocessing.user_videos import replaced_photos

        drop = replaced_photos(len(wp.get("videos") or []), len(wp.get("images") or wp.get("popup_image") or []))
        for i, p in enumerate(_resolve_attraction_prompt(wp)[drop:], start=drop):
            pan = normalize_camera_pan(p)
            if pan in (STILL_PRESET, *tuning.ATTRACTION_JUMP_CUT_PRESETS) or is_addon(pan) or package_missing(pan):
                continue
            if ai is None or (i < len(ai) and ai[i]):
                return True
    return False


def _clip_seconds(voice_seconds: float) -> float:
    return voice_seconds + tuning.ATTRACTION_NARRATION_TAIL_SECONDS if voice_seconds > 0 else voice_seconds


def clip_request(waypoint: dict, idx: int, audio_path: Optional[str] = None) -> dict:
    """What process_attraction_video makes the stop's clip from, beside its length."""
    label = waypoint.get("label", f"waypoint_{idx}")
    return {
        # `images` holds every photo; the editor saves only the first into `popup_image`.
        "popup_image_entry": waypoint.get("images") or waypoint.get("popup_image"),
        "prompt_text": _resolve_attraction_prompt(waypoint),
        "output_filename": attraction_output_filename(idx, label),
        "photo_cuts": read_photo_cuts(audio_path) if audio_path else None,
        "ai_flags": _resolve_attraction_ai(waypoint),
        "videos": waypoint.get("videos"),
        "video_sound": waypoint.get("videoSound"),
    }


def new_clip_kind(waypoint: dict, generator: Any) -> str:
    """How a new clip of the stop is made: a photo effect's name, or "footage"."""
    videos = waypoint.get("videos") or []
    if videos and not (waypoint.get("images") or waypoint.get("popup_image")):
        return "footage"
    return generator.new_clip_kind(_resolve_attraction_prompt(waypoint), _resolve_attraction_ai(waypoint), len(videos))


def clip_state(waypoint: dict, idx: int, generator: Any, voice_seconds: float, audio_path: Optional[str]) -> Optional[str]:
    """None when the next render keeps the stop's clip, else how it makes it: a photo effect's name, "refit" or "footage"."""
    request, target = clip_request(waypoint, idx, audio_path), _clip_seconds(voice_seconds)
    if waypoint.get("videos") and not request["popup_image_entry"]:
        from services.vdoprocessing.user_videos import clip_is_current

        current = clip_is_current(
            generator, waypoint["videos"], waypoint.get("videoSound") or [], target, request["output_filename"],
            waypoint.get("label", f"waypoint_{idx}"))
        return None if current else "footage"
    return generator.clip_state(target_audio_duration=target, **request)


def generate_waypoint_attraction_video(
    waypoint: dict,
    idx: int,
    generator: Any,
    target_audio_duration: float = 0.0,
    audio_path: Optional[str] = None,
    force: bool = False,
) -> Dict[str, Any]:
    popup_image_entry = waypoint.get("images") or waypoint.get("popup_image")
    label = waypoint.get("label", f"waypoint_{idx}")
    target_audio_duration = _clip_seconds(target_audio_duration)

    # Footage only: its own path. With photos too, both go through the photo pipeline as one clip.
    if waypoint.get("videos") and not popup_image_entry:
        return _footage_only_clip(waypoint, idx, label, generator, target_audio_duration, audio_path, force)

    if not popup_image_entry:
        return {"status": "skipped_no_image", "label": label}

    request = clip_request(waypoint, idx, audio_path)
    output_filename = request["output_filename"]
    result_path = generator.process_attraction_video(
        target_audio_duration=target_audio_duration, audio_path=audio_path, place_label=label, force=force, **request,
    )

    if result_path:
        return {
            "status": "generated",
            "label": label,
            "video_path": result_path,
            "audio_path": audio_path,
            "output_filename": output_filename,
        }

    # [NOTE] [Core] A None result here isn't necessarily a failure — a pending manifest means clips were generated but await frontend approval via attraction-finalize.
    manifest_path = generator._pending_manifest_path(output_filename)
    if manifest_path.exists():
        import json

        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)
        return {
            "status": "pending",
            "label": label,
            "clip_paths": manifest.get("clip_paths", []),
            "audio_path": audio_path,
            "output_filename": output_filename,
        }

    return {"status": "failed", "label": label, "output_filename": output_filename}


def _footage_only_clip(
    waypoint: dict, idx: int, label: str, generator: Any, target_audio_duration: float,
    audio_path: Optional[str], force: bool,
) -> Dict[str, Any]:
    """The attraction clip of a stop that has its own footage but no photo."""
    from services.vdoprocessing.user_videos import process_user_videos

    output_filename = attraction_output_filename(idx, label)
    with render_timings.piece("clip", "footage", output_filename) as timed:
        result_path = process_user_videos(
            generator, waypoint["videos"], waypoint.get("videoSound") or [], target_audio_duration,
            output_filename, place_label=label, force=force,
        )
        timed.units = render_timings.clip_info(result_path)[0] if result_path else 0
    if result_path:
        return {
            "status": "generated", "label": label, "video_path": result_path,
            "audio_path": audio_path, "output_filename": output_filename,
        }
    return {"status": "failed", "label": label, "output_filename": output_filename}


def skip_reason(waypoints: list, idx: int) -> Optional[str]:
    """Why the stop gets no attraction clip; None when it gets one."""
    from .render_look import _is_return_stop

    if no_attraction(waypoints[idx]):
        return passed_only_reason(waypoints[idx])
    if _is_return_stop(waypoints, idx):
        return "return stop (photo pops up in its leg)"
    return None if has_attraction_media(waypoints[idx]) else "no popup image configured"


def _skips_attraction(waypoints: list, idx: int, wp: dict, place_label: str) -> bool:
    reason = skip_reason(waypoints, idx)
    if reason is None:
        return False
    logger.info("Step 3: [%d/%d] Skipping '%s' — %s.", idx + 1, len(waypoints), place_label, reason)
    if no_attraction(wp):
        tracker.note(f"Skipped attraction video {idx + 1}/{len(waypoints)}: {place_label} ({reason})")
    return True


def _log_attraction_result(result: Dict[str, Any], idx: int, total: int, place_label: str) -> None:
    """Logs how one stop's attraction clip came out."""
    if result["status"] == "skipped_no_image":
        logger.info(
            "Step 3: [%d/%d] Skipping '%s' — no popup image configured.",
            idx + 1, total, place_label,
        )
    elif result["status"] == "generated":
        logger.info(
            "Step 3: [%d/%d] '%s' complete -> %s",
            idx + 1, total, place_label, result["video_path"],
        )
    elif result["status"] == "pending":
        logger.info(
            "Step 3: [%d/%d] '%s' has multiple clips pending approval — "
            "combining deferred, call attraction-finalize once ready.",
            idx + 1, total, place_label,
        )
    else:
        logger.warning(
            "Step 3: [%d/%d] '%s' FAILED to produce a video.",
            idx + 1, total, place_label,
        )


from .audio_step import is_passed_only, is_unvisited_stopby, no_attraction, passed_only_reason, read_photo_cuts  # noqa: E402,F401  (shared rule: see audio_step)


def render_attraction_videos(
    project_config_path: str,
    audio_durations: Optional[list[float]] = None,
    audio_paths: Optional[list[str]] = None,
    force: bool = False,
) -> list[str]:
    logger.info("Step 3: Generating attraction videos (ComfyUI/Wan2.2 I2V).")

    config_path = Path(project_config_path)
    if not config_path.exists():
        logger.warning("Step 3: No project config found at %s — skipping.", config_path)
        return []

    from services.config.job_config import JobConfigManager
    from services.vdoprocessing.comfyui_i2v_client import ComfyUII2VClient
    from services.vdoprocessing.img2vdo import AttractionVideoGenerator

    job_config = JobConfigManager(config_path)
    generator = AttractionVideoGenerator(job_config=job_config)

    waypoints = job_config.get("waypoints", [])
    if needs_wan(waypoints):
        ComfyUII2VClient().clear_queue()

    generated_videos = []
    audio_durations = audio_durations or []
    audio_paths = audio_paths or []

    for idx, wp in enumerate(waypoints):
        place_label = wp.get("label", f"waypoint_{idx}")
        if _skips_attraction(waypoints, idx, wp, place_label):
            continue

        tracker.show(f"Generating attraction video {idx + 1}/{len(waypoints)}: {place_label}")
        from services import tuning
        from services.vdoprocessing.comfyui_i2v_client import ComfyUII2VClient

        tuning.ensure_free_ram(
            f"attraction video {idx + 1}", relief=ComfyUII2VClient.stop_server
        )
        logger.info(
            "Step 3: [%d/%d] Generating attraction video for: '%s'",
            idx + 1, len(waypoints), place_label,
        )

        result = generate_waypoint_attraction_video(
            wp, idx, generator,
            target_audio_duration=audio_durations[idx] if idx < len(audio_durations) else 0.0,
            audio_path=audio_paths[idx] if idx < len(audio_paths) else None,
            force=force,
        )

        _log_attraction_result(result, idx, len(waypoints), place_label)
        if result["status"] == "generated":
            generated_videos.append(result["video_path"])

    tracker.clear()
    logger.info(
        "Step 3 complete: %d attraction video(s) produced.", len(generated_videos)
    )
    return generated_videos
