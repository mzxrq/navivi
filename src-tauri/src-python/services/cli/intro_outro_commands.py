# Notes: .agents/pymap/services/cli/intro_outro_commands.md

from pathlib import Path
from typing import Any, Dict, Optional

from services.logger.progress import tracker as _tracker


def test_intro_video(job_config_path: str, output_video_dir: Optional[str] = None) -> Dict[str, Any]:
    import json

    from services.vdoprocessing.videopipeline import render_intro_clip
    from services.vdoprocessing.videopipeline.audio_step import existing_audio_data
    from services.vdoprocessing.videopipeline.intro_step import place_overview_voice

    config_path = Path(job_config_path)
    if not config_path.exists():
        raise FileNotFoundError(f"job_config.json not found: {config_path}")

    from services.draft_timeline import note_made, part_key

    key = part_key(config_path, "intro")
    _tracker.show("Rendering intro clip...")
    # As long as the pipeline makes it: the opening voice already on disk (never generated here) and its {scene} cuts.
    settings = json.loads(config_path.read_text(encoding="utf-8")).get("settings") or {}
    voice = place_overview_voice(
        settings, existing_audio_data(str(config_path)), bool(settings.get("use_narration_cues", True)),
        lambda seconds, cues: render_intro_clip(str(config_path), duration_sec=seconds, cue_times=cues),
    )
    intro_path = voice["intro_path"]
    if intro_path:
        note_made(config_path, "intro", key)
    _tracker.clear()

    return {
        "success": bool(intro_path),
        "video_path": intro_path,
    }


def test_outro_video(job_config_path: str, output_video_dir: Optional[str] = None, force: bool = False) -> Dict[str, Any]:
    from services.vdoprocessing.videopipeline import render_outro_clip

    config_path = Path(job_config_path)
    if not config_path.exists():
        raise FileNotFoundError(f"job_config.json not found: {config_path}")

    from services.draft_timeline import note_made, part_key

    key = part_key(config_path, "outro")
    _tracker.show("Rendering outro clip...")
    outro_path = render_outro_clip(str(config_path), force=force)
    if outro_path:
        note_made(config_path, "outro", key)
    _tracker.clear()

    return {
        "success": bool(outro_path),
        "video_path": outro_path,
    }


def photo_board_spec(job_config_path: str) -> Dict[str, Any]:
    from services.photoboard.spec import board_spec

    config_path = Path(job_config_path)
    if not config_path.exists():
        raise FileNotFoundError(f"job_config.json not found: {config_path}")

    _tracker.show("Drawing the photo board...")
    spec = board_spec(config_path)
    _tracker.clear()
    return {"success": True, "spec": spec}
