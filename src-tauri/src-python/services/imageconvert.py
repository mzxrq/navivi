# Notes: .agents/pymap/services/imageconvert.md

import subprocess
import tempfile
from pathlib import Path
from typing import Dict, Iterable

HEIF_SUFFIXES = {".heic", ".heif"}
JPEG_QUALITY = 92

# Exif sub-directories Pillow only writes back once they have been read.
_EXIF_IFD = 0x8769
_GPS_IFD = 0x8825
_ORIENTATION = 0x0112


class HeifUnavailable(RuntimeError):
    pass


def is_heif(path) -> bool:
    return Path(path).suffix.lower() in HEIF_SUFFIXES


def _register_heif() -> None:
    try:
        import pillow_heif
    except ImportError as exc:
        raise HeifUnavailable(
            "HEIC photos need the \"Photo and document helpers\" add-on. Install it in Settings > Add-ons."
        ) from exc
    pillow_heif.register_heif_opener()


def _free_name(out_dir: Path, stem: str, suffix: str = ".jpg") -> Path:
    candidate = out_dir / f"{stem}{suffix}"
    n = 2
    while candidate.exists():
        candidate = out_dir / f"{stem}_{n}{suffix}"
        n += 1
    return candidate


def convert_to_jpeg(src, out_dir) -> Path:
    """Writes `src` as a JPEG into `out_dir` (never over an existing file) and returns its path."""
    from PIL import Image, ImageOps

    _register_heif()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as opened:
        image = ImageOps.exif_transpose(opened)  # applies the orientation tag, and drops it from the copy
        exif = image.getexif()
        exif.get_ifd(_EXIF_IFD)
        exif.get_ifd(_GPS_IFD)
        exif[_ORIENTATION] = 1
        dest = _free_name(out_dir, Path(src).stem)
        image.convert("RGB").save(dest, "JPEG", quality=JPEG_QUALITY, exif=exif)
    return dest


def photo_to_clip(src, out_dir, seconds: float) -> Path:
    from PIL import Image, ImageOps

    from services import tuning
    from services.tts.ttsengine import FFmpegManager

    if is_heif(src):
        _register_heif()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        frame = Path(tmp) / "frame.png"
        with Image.open(src) as opened:
            image = ImageOps.exif_transpose(opened).convert("RGB")
        ImageOps.pad(image, (1920, 1080), color="black").save(frame)
        dest = _free_name(out_dir, Path(src).stem, ".mp4")
        partial = dest.with_name(f".{dest.stem}.partial.mp4")  # the editor lists the folder, and keeps what it read first
        result = subprocess.run(
            [FFmpegManager.resolve_ffmpeg_bin(), "-y", *tuning.ffmpeg_log_args(), "-loop", "1", "-framerate", "30",
             "-i", str(frame), "-t", f"{seconds:.3f}", "-c:v", "libx264", *tuning.ffmpeg_thread_args(),
             "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(partial)],
            capture_output=True, encoding="utf-8", errors="replace",
        )
    if result.returncode != 0:
        partial.unlink(missing_ok=True)
        raise RuntimeError(result.stderr.strip() or "ffmpeg could not make the clip")
    partial.replace(dest)
    return dest


def photos_to_clips(paths: Iterable[str], out_dir, seconds: float) -> Dict[str, Dict[str, str]]:
    """Same reply shape as convert_images, with an mp4 per photo."""
    images: Dict[str, str] = {}
    failed: Dict[str, str] = {}
    for path in paths:
        try:
            images[str(path)] = str(photo_to_clip(path, out_dir, seconds))
        except HeifUnavailable:
            raise
        except Exception as exc:
            failed[str(path)] = f"{type(exc).__name__}: {exc}"
    return {"images": images, "failed": failed}


def convert_images(paths: Iterable[str], out_dir) -> Dict[str, Dict[str, str]]:
    images: Dict[str, str] = {}
    failed: Dict[str, str] = {}
    for path in paths:
        if not is_heif(path):
            continue
        try:
            images[str(path)] = str(convert_to_jpeg(path, out_dir))
        except HeifUnavailable:
            raise
        except Exception as exc:  # a damaged photo should not stop the others
            failed[str(path)] = f"{type(exc).__name__}: {exc}"
    return {"images": images, "failed": failed}
