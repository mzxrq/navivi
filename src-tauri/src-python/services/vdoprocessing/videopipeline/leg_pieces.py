# Notes: .agents/pymap/services/vdoprocessing/videopipeline/leg_pieces.md

import json
import re
import subprocess
from pathlib import Path
from typing import Optional

from services import tuning
from services.vdoprocessing.cliptiming import read_audio_offset

from .helpers import logger

_RESIDENTIAL_LEG_RE = re.compile(r"02_waypoint_(\d+)_")

_MIN_PAD_SECONDS = 0.05

END_BUFFER_SECONDS = 0.0


def _pad_video_tail(ffmpeg_cmd: str, video_path: str, pad_seconds: float) -> Optional[str]:
    src = Path(video_path)
    padded = src.with_name(f"{src.stem}_padded{src.suffix}")
    if padded.exists() and padded.stat().st_mtime >= src.stat().st_mtime:
        from services.tts.ttsengine import FFmpegManager

        try:
            want = FFmpegManager.get_media_duration(str(src)) + pad_seconds
            if abs(FFmpegManager.get_media_duration(str(padded)) - want) <= 0.1:
                return str(padded)
        except (RuntimeError, OSError):
            pass
    cmd = [
        ffmpeg_cmd, "-y", *tuning.ffmpeg_log_args(), "-i", str(src),
        "-vf", f"tpad=stop_mode=clone:stop_duration={pad_seconds:.3f}",
        "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        str(padded),
    ]
    proc = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0 or not padded.exists():
        logger.warning("Narration split: failed to pad '%s' — %s", src.name, proc.stderr)
        return None
    return str(padded)


def piece_manifest(folder: Path) -> dict[str, tuple[int, Optional[str]]]:
    manifest: dict[str, tuple[int, Optional[str]]] = {}
    for plan_path in folder.glob("*_pieces.json"):
        try:
            with open(plan_path, "r", encoding="utf-8") as f:
                plan = json.load(f)
        except (OSError, json.JSONDecodeError):
            continue
        leg = plan.get("leg") if isinstance(plan, dict) else None
        if isinstance(leg, int):
            for entry in plan.get("pieces", []):
                manifest[entry.get("file")] = (leg, entry.get("target_waypoint_id"))
    return manifest


def piece_entry(source: str) -> Optional[tuple[int, Optional[str]]]:
    path = Path(source)
    return piece_manifest(path.parent).get(f"{path.stem.replace('_padded', '')}{path.suffix}")


def piece_leg(source: str) -> Optional[int]:
    """The leg a piece belongs to: from the renderer's plan, else (older renders) from its `02_waypoint_NN_` file name."""
    entry = piece_entry(source)
    if entry:
        return entry[0]
    match = _RESIDENTIAL_LEG_RE.search(Path(source).name)
    return int(match.group(1)) if match else None


def _read_piece_targets(plan_path: Path) -> Optional[dict[str, Optional[str]]]:
    """{piece file name: target waypoint id} from a leg's piece plan, or None when it has no readable plan."""
    if not plan_path.exists():
        return None
    target_id_by_file: dict[str, Optional[str]] = {}
    try:
        with open(plan_path, "r", encoding="utf-8") as f:
            plan = json.load(f)
        for entry in plan.get("pieces", []):
            target_id_by_file[entry.get("file")] = entry.get("target_waypoint_id")
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Narration split: could not read piece plan '%s' — %s", plan_path, exc)
        return None
    return target_id_by_file


def _fit_piece_to_narration(ffmpeg_cmd: str, video_path: str, target_audio: str) -> str:
    """The piece's clip, padded when its target's narration outlasts it (the clip itself when it fits or can't be probed)."""
    from services.tts.ttsengine import FFmpegManager

    try:
        target_dur = FFmpegManager.get_media_duration(target_audio)
        piece_dur = FFmpegManager.get_media_duration(video_path)
    except (RuntimeError, OSError) as exc:
        logger.warning("Narration split: could not probe durations for '%s' — %s", video_path, exc)
        return video_path

    needed = read_audio_offset(video_path) + target_dur + END_BUFFER_SECONDS - piece_dur
    if needed > _MIN_PAD_SECONDS:
        padded = _pad_video_tail(ffmpeg_cmd, video_path, needed)
        if padded:
            return padded
    return video_path


def compute_leg_narration_splits(
    video_paths: list[str],
    audio_paths: Optional[list[str]],
    subtitle_paths: Optional[list[str]],
    waypoints: Optional[list[dict]],
    project_dir: str,
) -> tuple[list[str], dict[str, tuple[Optional[str], Optional[str]]]]:
    audio_paths = audio_paths or []
    subtitle_paths = subtitle_paths or []
    waypoints = waypoints or []
    id_to_position = {wp.get("id"): pos for pos, wp in enumerate(waypoints) if wp.get("id")}

    updated_video_paths = list(video_paths)
    splits: dict[str, tuple[Optional[str], Optional[str]]] = {}

    legs_by_number: dict[int, list[int]] = {}
    for i, video_path in enumerate(video_paths):
        leg = piece_leg(video_path)
        if leg is None:
            continue
        legs_by_number.setdefault(leg, []).append(i)

    if not legs_by_number:
        return updated_video_paths, splits

    try:
        from services.tts.ttsengine import FFmpegManager
        ffmpeg_cmd = FFmpegManager.resolve_ffmpeg_bin()
    except (RuntimeError, OSError) as exc:
        logger.warning("Narration split: ffmpeg unavailable — %s", exc)
        return updated_video_paths, splits

    for leg_num, piece_indexes in legs_by_number.items():
        piece_paths = [video_paths[i] for i in piece_indexes]
        target_id_by_file = {Path(p).name: entry[1] for p in piece_paths if (entry := piece_entry(p))} or _read_piece_targets(
            Path(piece_paths[0]).parent / f"02_waypoint_{leg_num:02d}_pieces.json")  # older render: the plan named by the leg's file name
        if target_id_by_file is None:
            continue

        for video_idx, video_path in zip(piece_indexes, piece_paths):
            wp_id = target_id_by_file.get(Path(video_path).name)
            if not wp_id or wp_id not in id_to_position:
                continue
            t_idx = id_to_position[wp_id]
            if not (t_idx < len(audio_paths)) or not audio_paths[t_idx]:
                # A target with no narration (e.g. a stop-by) walks silently, never with the departure's voice.
                splits[Path(video_path).stem] = (None, None)
                continue
            target_audio = audio_paths[t_idx]
            target_subtitle = subtitle_paths[t_idx] if t_idx < len(subtitle_paths) else None

            final_video_path = _fit_piece_to_narration(ffmpeg_cmd, video_path, target_audio)
            if final_video_path != video_path:
                updated_video_paths[video_idx] = final_video_path
            splits[Path(final_video_path).stem] = (target_audio, target_subtitle)

    return updated_video_paths, splits
