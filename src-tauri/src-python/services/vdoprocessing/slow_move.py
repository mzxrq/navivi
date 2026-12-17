# Notes: .agents/pymap/services/vdoprocessing/slow_move.md

import math
import random
import shutil
import subprocess
from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np

from services import tuning
from services.logger.logger import setup_logger
from services.vdoprocessing.camera_pan import normalize_camera_pan
from services.vdoprocessing.video_frames import raw_encoder_command

logger = setup_logger("SlowMove")

_MOVING = {"panright", "panleft", "panup", "pandown", "walkin", "walkback", "zoomin", "zoomout"}


def _random_drift(rng: random.Random) -> tuple:
    angle = rng.uniform(0.0, 2.0 * math.pi)
    strength = rng.uniform(0.3, 1.0)
    rate = tuning.ATTRACTION_SLOW_MOVE_ZOOM_PER_SEC * rng.uniform(0.75, 1.25)
    return math.cos(angle) * strength, math.sin(angle) * strength, rate


def is_moving_preset(camera_pan) -> bool:
    key = normalize_camera_pan(camera_pan)
    return key in _MOVING


def _progress(t: float, gap: float, ease: float = 1.0) -> float:
    ease = min(ease, gap)
    cruise = gap - ease
    if t <= cruise:
        return t
    u = min(t, gap) - cruise
    return cruise + u - u * u / (2 * ease)


def _last_frame(video_path: str) -> Optional[np.ndarray]:
    cap = cv2.VideoCapture(video_path)
    last = None
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            last = frame
    finally:
        cap.release()
    return last


def _fps(video_path: str) -> float:
    cap = cv2.VideoCapture(video_path)
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
    finally:
        cap.release()
    return fps if fps and fps > 0 else float(tuning.COMFYUI_FPS)


def _scale_about_centre(frame: np.ndarray, scale: float) -> np.ndarray:
    h, w = frame.shape[:2]
    m = np.array(
        [[scale, 0.0, w / 2 * (1 - scale)], [0.0, scale, h / 2 * (1 - scale)]],
        dtype=np.float32,
    )
    return cv2.warpAffine(frame, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)


def zoom_out_scales(gap: float, fps: float, frames: int):
    travel = _progress(gap, gap)
    total = min(tuning.ATTRACTION_SLOW_MOVE_ZOOM_PER_SEC * travel, tuning.ATTRACTION_SLOW_MOVE_MAX_ZOOM_OUT)
    start = 1.0 + total
    tail = [start - total * (_progress(i / fps, gap) / travel if travel > 0 else 1.0) for i in range(1, frames + 1)]
    return start, tail


def _extend_with_zoom_out(video_path: str, gap: float, output_path: str) -> Optional[str]:
    from services.tts.ttsengine import FFmpegManager

    fps = _fps(video_path)
    frames = max(1, int(round(gap * fps)))
    start, tail = zoom_out_scales(gap, fps, frames)

    cap = cv2.VideoCapture(video_path)
    ok, first = cap.read()
    if not ok:
        cap.release()
        return None
    h, w = first.shape[:2]
    proc = subprocess.Popen(
        [
            FFmpegManager.resolve_ffmpeg_bin(), "-y", *tuning.ffmpeg_pipe_log_args(),
            "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", f"{fps:.3f}", "-i", "-",
            "-c:v", "libx264", *tuning.ffmpeg_thread_args(), "-crf", "18", "-preset", "fast",
            "-pix_fmt", "yuv420p", output_path,
        ],
        stdin=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    try:
        last = first
        frame = first
        while frame is not None:
            last = frame
            proc.stdin.write(_scale_about_centre(frame, start).tobytes())
            ok, frame = cap.read()
            if not ok:
                frame = None
        for scale in tail:
            proc.stdin.write(_scale_about_centre(last, scale).tobytes())
        proc.stdin.close()
        if proc.wait() != 0:
            logger.warning("Zoom-out tail failed: %s", proc.stderr.read().decode("utf-8", "replace"))
            return None
    except Exception:
        proc.kill()
        raise
    finally:
        cap.release()
    logger.info(
        "Filled %.1fs after %s with a slow zoom-out (clip shown at %.1f%%, ending at 100%%).",
        gap, video_path, start * 100,
    )
    return output_path


def _extend_with_photo(video_path: str, photo_path: str, gap: float, output_path: str) -> Optional[str]:
    from services.tts.ttsengine import FFmpegManager

    cap = cv2.VideoCapture(video_path)
    try:
        w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    finally:
        cap.release()
    if not w or not h:
        return None
    fps = _fps(video_path)
    current = FFmpegManager.get_media_duration(video_path)
    fade = min(tuning.ATTRACTION_TAIL_PHOTO_FADE_SECONDS, current / 2, gap)
    norm = f"fps={fps:.3f},setsar=1,format=yuv420p"
    still = f"[1:v]scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h},{norm}[b]"
    join = (
        f"[a][b]xfade=transition=fade:duration={fade:.3f}:offset={current - fade:.3f}[v]" if fade > 0.01
        else "[a][b]concat=n=2:v=1:a=0[v]"
    )
    result = subprocess.run(
        [
            FFmpegManager.resolve_ffmpeg_bin(), "-y", *tuning.ffmpeg_log_args(),
            "-i", video_path, "-loop", "1", "-t", f"{gap + fade:.3f}", "-i", photo_path,
            "-filter_complex", f"[0:v]{norm}[a];{still};{join}", "-map", "[v]",
            "-c:v", "libx264", *tuning.ffmpeg_thread_args(), "-crf", "18", "-preset", "fast",
            "-pix_fmt", "yuv420p", output_path,
        ],
        capture_output=True, encoding="utf-8", errors="replace",
    )
    if result.returncode != 0:
        logger.warning("Photo tail failed: %s", result.stderr.strip())
        return None
    logger.info("Filled %.1fs after %s with the original photo (%.1fs dissolve).", gap, video_path, fade)
    return output_path


def _extend_with_reverse(video_path: str, gap: float, output_path: str) -> Optional[str]:
    import tempfile

    from services.tts.ttsengine import FFmpegManager

    ffmpeg = FFmpegManager.resolve_ffmpeg_bin()
    current = FFmpegManager.get_media_duration(video_path)
    if current <= 0.2:
        return None
    work = Path(tempfile.mkdtemp(prefix="navivi_reverse_"))
    try:
        def cut(name: str, vf: str) -> Optional[Path]:
            out = work / name
            run = subprocess.run(
                [ffmpeg, "-y", *tuning.ffmpeg_log_args(), "-i", video_path, "-an", "-vf", vf,
                 "-c:v", "libx264", *tuning.ffmpeg_thread_args(), "-crf", "16", "-preset", "fast",
                 "-pix_fmt", "yuv420p", str(out)],
                capture_output=True, encoding="utf-8", errors="replace",
            )
            if run.returncode != 0:
                logger.warning("Reverse tail failed: %s", run.stderr.strip())
                return None
            return out

        backward = cut("back.mp4", "reverse,trim=start_frame=1,setpts=PTS-STARTPTS")
        forward = cut("again.mp4", "trim=start_frame=1,setpts=PTS-STARTPTS")
        if backward is None or forward is None:
            return None
        pieces = [Path(video_path)]
        piece = current - 1.0 / _fps(video_path)  # each copy lost its first frame
        covered, turn = current, 0
        while covered < current + gap:
            pieces.append(backward if turn % 2 == 0 else forward)
            covered += piece
            turn += 1
        listing = work / "list.txt"
        from services.ffconcat import concat_entry

        listing.write_text("".join(concat_entry(str(p)) for p in pieces), encoding="utf-8")
        run = subprocess.run(
            [ffmpeg, "-y", *tuning.ffmpeg_log_args(), "-f", "concat", "-safe", "0", "-i", str(listing),
             "-t", f"{current + gap:.3f}", "-c:v", "libx264", *tuning.ffmpeg_thread_args(), "-crf", "18",
             "-preset", "fast", "-pix_fmt", "yuv420p", output_path],
            capture_output=True, encoding="utf-8", errors="replace",
        )
        if run.returncode != 0:
            logger.warning("Reverse tail failed: %s", run.stderr.strip())
            return None
        logger.info("Filled %.1fs after %s by playing it back and forth.", gap, video_path)
        return output_path
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _write_push_in_tail(
    frame: np.ndarray, frames: int, fps: float, gap: float, rate: float, drift: Tuple[float, float], tail_path: str,
) -> bool:
    """Encodes `frames` of a slow push-in over the clip's last frame into `tail_path`; False when ffmpeg fails."""
    h, w = frame.shape[:2]
    dx, dy = drift
    proc = subprocess.Popen(
        raw_encoder_command(w, h, fps, tail_path, 18), stdin=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    try:
        for i in range(1, frames + 1):
            scale = 1.0 + rate * _progress(i / fps, gap)
            # Drift uses up to 90% of the margin the push-in has made.
            margin_x = (scale - 1.0) * w / 2 * 0.9
            margin_y = (scale - 1.0) * h / 2 * 0.9
            cx, cy = w / 2 + dx * margin_x, h / 2 + dy * margin_y
            m = np.array(
                [[scale, 0.0, w / 2 - scale * cx], [0.0, scale, h / 2 - scale * cy]],
                dtype=np.float32,
            )
            out = cv2.warpAffine(frame, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
            proc.stdin.write(out.tobytes())
        proc.stdin.close()
        if proc.wait() != 0:
            logger.warning("Slow move tail failed: %s", proc.stderr.read().decode("utf-8", "replace"))
            return False
    except Exception:
        proc.kill()
        raise
    return True


def extend_with_slow_move(
    video_path: str, target_duration: float, camera_pan, output_path: str,
    rng: Optional[random.Random] = None, photo_path: Optional[str] = None,
) -> Optional[str]:
    key = normalize_camera_pan(camera_pan)
    if key not in _MOVING:
        return None
    try:
        from services.tts.ttsengine import FFmpegManager

        current = FFmpegManager.get_media_duration(video_path)
        gap = target_duration - current
        if gap <= 0.05:
            return None
        if tuning.ATTRACTION_SLOW_MOVE_STYLE == "reverse":
            return _extend_with_reverse(video_path, gap, output_path)
        if tuning.ATTRACTION_SLOW_MOVE_STYLE == "photo":
            # No photo (a refit of a finished clip, which already ends on it): hold.
            return _extend_with_photo(video_path, photo_path, gap, output_path) if photo_path else None
        # A dolly-in or walk keeps pushing in; a zoom-out tail would reverse it.
        if tuning.ATTRACTION_SLOW_MOVE_STYLE == "zoomout" and key not in ("zoomin", "walkin"):
            return _extend_with_zoom_out(video_path, gap, output_path)
        frame = _last_frame(video_path)
        if frame is None:
            return None
        fps = _fps(video_path)
        h, w = frame.shape[:2]
        dx, dy, rate = _random_drift(rng or random.Random())
        if key in ("zoomin", "walkin"):
            dx = dy = 0.0
        frames = max(1, int(round(gap * fps)))

        tail_path = str(Path(output_path).with_suffix(".tail.mp4"))
        ffmpeg = FFmpegManager.resolve_ffmpeg_bin()
        if not _write_push_in_tail(frame, frames, fps, gap, rate, (dx, dy), tail_path):
            return None

        concat = subprocess.run(
            [
                ffmpeg, "-y", *tuning.ffmpeg_log_args(), "-i", video_path, "-i", tail_path,
                "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]", "-map", "[v]",
                "-c:v", "libx264", *tuning.ffmpeg_thread_args(), "-crf", "18", "-preset", "fast",
                "-pix_fmt", "yuv420p", output_path,
            ],
            capture_output=True, encoding="utf-8", errors="replace",
        )
        Path(tail_path).unlink(missing_ok=True)
        if concat.returncode != 0:
            logger.warning("Slow move join failed: %s", concat.stderr.strip())
            return None
        logger.info(
            "Filled %.1fs after %s with a slow move (drift %.2f, %.2f; +%.1f%%/s).",
            gap, video_path, dx, dy, rate * 100,
        )
        return output_path
    except Exception as exc:
        logger.warning("Slow move failed for %s (%s) - keeping the last-frame hold.", video_path, exc)
        return None
