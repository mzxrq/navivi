# Notes: .agents/pymap/services/cli/gps_commands.md

from pathlib import Path
from typing import Any, Dict, List, Optional

from services.logger.progress import tracker as _tracker
from services.vdoprocessing.videopipeline.helpers import project_route_video_dir
from .helpers import _apply_pipeline_settings


def test_gps(job_config_path: str) -> Dict[str, Any]:
    from services.vdoprocessing.videopipeline import process_gps

    config_path = Path(job_config_path)
    if not config_path.exists():
        raise FileNotFoundError(f"job_config.json not found: {config_path}")

    _tracker.show("Parsing GPS track...")
    cleaned_route = process_gps(str(config_path))
    _tracker.clear()
    return {
        "success": True,
        "summary": cleaned_route.get("summary", {}),
    }


def _existing_narration(config_path: str) -> dict:
    import json

    from services.vdoprocessing.videopipeline.audio_step import existing_audio_data
    from services.vdoprocessing.videopipeline.narration_step import add_overview_cues, record_cue_times

    _apply_pipeline_settings(config_path)
    add_overview_cues(config_path)  # tags only: the audio on disk stays valid
    audio = existing_audio_data(config_path)
    with open(config_path, "r", encoding="utf-8") as f:
        use_cues = bool(json.load(f).get("settings", {}).get("use_narration_cues", True))
    if use_cues:
        record_cue_times(config_path, audio)
    else:
        audio["overview_cue_times"] = {}
    if audio.get("intro_voice") and audio.get("overview_audio_duration"):
        # As the pipeline places it: the overview's own voice starts INTRO_MAP_LEAD_SECONDS in.
        from services import tuning

        lead = tuning.INTRO_MAP_LEAD_SECONDS
        audio["overview_cue_times"] = {
            k: float(v) + lead for k, v in (audio.get("overview_cue_times") or {}).items() if not str(k).startswith("scene")
        }
        audio["overview_audio_duration"] += lead
    return audio


def _estimated_voices(config_path: str, audio: dict) -> None:
    """A walk planned before its voice exists is as long as the voice will be."""
    from services.draft_timeline import read_course

    voices, had = read_course(config_path).leg_voices, audio.get("audio_durations") or []
    lengths = [had[i] if i < len(had) else 0.0 for i in range(max([len(had), *(i + 1 for i in voices)]))]
    audio["audio_durations"] = [seconds or (voices[i].seconds if i and i in voices else seconds) for i, seconds in enumerate(lengths)]  # no walk leads to 0: never said


def test_overview_video(
    job_config_path: str, output_video_dir: str | None = None, force: bool = False
) -> Dict[str, Any]:
    from services.vdoprocessing.videopipeline import process_gps, render_route_video

    config_path = Path(job_config_path)
    if not config_path.exists():
        raise FileNotFoundError(f"job_config.json not found: {config_path}")

    output_video_dir = output_video_dir or str(project_route_video_dir(config_path.parent))
    from services.draft_timeline import note_made, part_key

    key = part_key(config_path, "overview")
    _tracker.show("Parsing GPS track...")
    cleaned_route = process_gps(str(config_path))
    _tracker.clear()

    _tracker.show("Rendering overview video...")
    audio = _existing_narration(str(config_path))
    video_paths = render_route_video(
        cleaned_route=cleaned_route,
        project_config_path=str(config_path),
        output_video_dir=output_video_dir,
        overview_audio_duration=audio.get("overview_audio_duration"),
        overview_cue_times=audio.get("overview_cue_times"),
        force=force,
        render_mode="overview",
    )
    if video_paths:
        note_made(config_path, "overview", key)
    _tracker.clear()

    return {
        "success": True,
        "video_paths": video_paths,
        "summary": cleaned_route.get("summary", {}),
    }


def test_overview_map(job_config_path: str, output_path: Optional[str] = None) -> Dict[str, Any]:
    from services.config.job_config import JobConfigManager
    from services.mapfetcher.mapfetcher import MapFetcher
    from services.vdoprocessing.videopipeline import process_gps
    from services.vdoprocessing.videopipeline.overview_framing import _adaptive_overview_padding, overview_bounding_box

    config_path = Path(job_config_path)
    if not config_path.exists():
        raise FileNotFoundError(f"job_config.json not found: {config_path}")

    route_df = process_gps(str(config_path))["route"]
    job_config = JobConfigManager(str(config_path))
    fetcher = MapFetcher(job_config=job_config)
    padding = _adaptive_overview_padding(route_df)
    bbox = overview_bounding_box(fetcher, route_df, job_config.data, config_path.parent)
    target = output_path or str(
        config_path.parent / "assets" / "image" / "map" / "overview_map_preview.png"
    )
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    saved, extent, size = fetcher.fetch_image(bounding_box=bbox, output_filename=target, raster=True)  # framing only
    return {"success": True, "map_path": saved, "padding_factor": padding, "extent": list(extent), "size": list(size)}


def test_residential_video(
    job_config_path: str,
    output_video_dir: str | None = None,
    fps: Optional[int] = None,
    speed_kmh: Optional[float] = None,
    force: bool = False,
    leg_index: Optional[int] = None,
    leg_file: Optional[int] = None,
    live_only: bool = False,
) -> Dict[str, Any]:
    config_path = Path(job_config_path)
    if not config_path.exists():
        raise FileNotFoundError(f"job_config.json not found: {config_path}")

    output_video_dir = Path(output_video_dir) if output_video_dir else project_route_video_dir(config_path.parent)
    output_video_dir.mkdir(parents=True, exist_ok=True)

    from services.vdoprocessing.videopipeline import process_gps, render_route_video

    _tracker.show("Parsing GPS track...")
    cleaned_route = process_gps(str(config_path))
    _tracker.clear()

    _tracker.show("Rendering residential video...")
    audio = _existing_narration(str(config_path))
    key = None
    if live_only:
        _estimated_voices(str(config_path), audio)
    elif leg_file is not None:
        key = _walk_key(config_path, leg_file)
    video_paths = render_route_video(
        cleaned_route=cleaned_route,
        project_config_path=str(config_path),
        output_video_dir=str(output_video_dir),
        audio_durations=audio.get("audio_durations"),
        audio_pauses=audio.get("audio_pauses"),
        force=force,
        render_mode="residential",
        leg_index=leg_index,
        leg_file=leg_file,
        live_only=live_only,
    )
    _tracker.clear()
    if live_only:
        return {"success": True}

    if key and video_paths:
        from services.draft_timeline import note_recorded

        note_recorded(config_path, leg_file, key)
    video_paths = _pad_stopby_pieces(config_path, video_paths, audio)
    return {
        "success": bool(video_paths),
        "video_paths": video_paths,
    }


def _walk_key(config_path: Path, leg_file: int) -> Optional[str]:
    from services.draft_timeline import read_course, walk_key

    course = read_course(config_path)
    return next((walk_key(course, a, b) for a, b in course.leg_ends() if a + 1 == leg_file), None)


def _pad_stopby_pieces(config_path: Path, video_paths: List[str], audio: Dict[str, Any]) -> List[str]:
    """The legs' clips with the same stop-by piece padding the pipeline applies after its render."""
    import json

    from services.vdoprocessing.videopipeline.leg_pieces import compute_leg_narration_splits

    waypoints = json.loads(config_path.read_text(encoding="utf-8")).get("waypoints", [])
    video_paths, _splits = compute_leg_narration_splits(
        video_paths, audio.get("audio_paths"), None, waypoints, str(config_path.parent)
    )
    return video_paths
