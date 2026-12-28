# Notes: .agents/pymap/services/projectfiles.md

import hashlib
import json
import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Union

META_DIR = ".navivi"

ROUTE_CACHE = ("routecache.json", ".routecache.json")
NARRATION_CUES = ("narration_cues.json", ".narration_cues.json")
OVERVIEW_NARRATION = ("overview_narration.json", ".overview_narration.json")
CLIP_INPUTS = ("clip_inputs.json", ".clip_inputs.json")

PathLike = Union[str, os.PathLike]


def meta_dir(project_dir: PathLike) -> Path:
    return Path(project_dir) / META_DIR


def meta_path(project_dir: PathLike, names: tuple) -> Path:
    """Where `names` is written: always in .navivi (the folder is created)."""
    folder = meta_dir(project_dir)
    folder.mkdir(parents=True, exist_ok=True)
    return folder / names[0]


def meta_file(project_dir: PathLike, names: tuple) -> Path:
    """Where `names` is read from: .navivi, else the old name in the project root."""
    current = meta_dir(project_dir) / names[0]
    if current.exists():
        return current
    legacy = Path(project_dir) / names[1]
    return legacy if legacy.exists() else current


def gps_data_dir(project_dir: PathLike) -> Path:
    return meta_dir(project_dir) / "gpsdata"


def _shared_cache_base() -> Path:
    override = os.environ.get("NAVIVI_CACHE_DIR")
    return Path(override) if override else Path.home() / "Documents" / "Navivi" / "Cache"


def tts_cache_dir() -> Path:
    """Narration lines already spoken, shared by every project."""
    return _shared_cache_base() / "tts"


def dictionary_cache_dir() -> Path:
    """Downloaded dictionaries (JMnedict), shared by every project."""
    return _shared_cache_base() / "dictionaries"


def font_index_path() -> Path:
    """What the installed fonts are called and look like (localization/fonts.py)."""
    return _shared_cache_base() / "font_index.json"


def tile_cache_dir() -> Path:
    """Map tiles are shared by every project (and never archived with one)."""
    return _shared_cache_base() / "tiles"


def hud_cache_dir() -> Path:
    """Info box pictures by content, shared by every project (hudtheme/render.py)."""
    return _shared_cache_base() / "hud"


def export_cache_dir() -> Path:
    """Finished pieces of exported videos by content (vdoprocessing/export_pieces.py)."""
    return _shared_cache_base() / "export"


def media_facts_path() -> Path:
    """Lengths and sizes of media files already measured (media_facts.py)."""
    return _shared_cache_base() / "media_facts.json"


def live_cache_dir(project_dir: "PathLike") -> Path:
    """The project's walks as the video editor plays them (pydeckrecorder/live_plan.py), one folder per walk."""
    project = os.path.abspath(project_dir)
    key = hashlib.sha1(os.path.normcase(project).encode("utf-8")).hexdigest()[:8]
    return _shared_cache_base() / "live" / f"{os.path.basename(project)}-{key}"


_LOCK_LEFT_SECONDS = 10  # a lock this old was left by a process that was ended


def write_atomic(path: "PathLike", data: Union[str, bytes]) -> None:
    path = Path(path)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.part")
    try:
        if isinstance(data, bytes):
            tmp.write_bytes(data)
        else:
            tmp.write_text(data, encoding="utf-8")
        for attempt in range(5):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.1 * (attempt + 1))
    finally:
        tmp.unlink(missing_ok=True)


@contextmanager
def locked(path: "PathLike", timeout: float = 5.0) -> Iterator[None]:
    """Reading and changing `path` without another process doing so meanwhile; past `timeout` it goes on without."""
    lock, held, until = Path(path).with_name(f".{Path(path).name}.lock"), False, time.monotonic() + timeout
    while not held:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
            held = True
        except (FileExistsError, PermissionError):  # Windows: denied while the other one is deleting it
            try:
                if time.time() - lock.stat().st_mtime > _LOCK_LEFT_SECONDS:
                    lock.unlink()
                    continue
            except OSError:
                pass
            if time.monotonic() > until:
                break
            time.sleep(0.02)
        except OSError:
            break
    try:
        yield
    finally:
        if held:
            try:
                lock.unlink()
            except OSError:
                pass


def write_json_atomic(path: "PathLike", obj: Any, **dump_kwargs: Any) -> None:
    write_atomic(path, json.dumps(obj, **{"ensure_ascii": False, "indent": 2, **dump_kwargs}))


def save_image_atomic(image: Any, path: "PathLike") -> None:
    """A PIL image saved like write_atomic, in the format its file extension names."""
    import io

    from PIL import Image

    buf = io.BytesIO()
    image.save(buf, format=Image.registered_extensions()[Path(path).suffix.lower()])
    write_atomic(path, buf.getvalue())


def replace_into(tmp: "PathLike", path: "PathLike") -> None:
    """A finished file written beside `path` (by ffmpeg, say) swapped in, with write_atomic's retry."""
    for attempt in range(5):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.1 * (attempt + 1))


def output_is_valid(path, min_bytes: int = 1024) -> bool:
    try:
        p = Path(path)
        return p.is_file() and p.stat().st_size >= min_bytes
    except OSError:
        return False


def read_json_object(path: Path) -> dict:
    """A saved JSON object, or {} when the file is missing, broken or not an object."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}
