# Notes: .agents/pymap/services/localization/fonts.md

from __future__ import annotations

import hashlib
import json
import os
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from services.logger.logger import setup_logger

logger = setup_logger("Fonts")

_INDEX_VERSION = 1  # bumped when _read_fonts finds something else in the same files
_FONT_EXTS = {".ttf", ".otf", ".ttc", ".otc"}
# Typographic family (16) when present, else the legacy family (1).
_FAMILY_NAME_IDS = (16, 1)

# Language groups the font picker shows, in order. Other fonts are left out of it.
FONT_LANGUAGES = ("ja", "en")
# OS/2 ulCodePageRange1 bits.
_CP_LATIN1, _CP_LATIN2, _CP_JAPANESE, _CP_CHINESE, _CP_KOREAN, _CP_SYMBOL = 0, 1, 17, 18, 19, 31
_CP_CJK = range(17, 22)
_KANA = (0x3042, 0x30A2)  # あ ア
_MAX_OTHER_LETTERS = 30
_MAX_SYMBOLS = 300


def _user_font_dir() -> Optional[Path]:
    """Where fonts installed for this Windows user (and the app's downloads) live."""
    local = os.environ.get("LOCALAPPDATA")
    return Path(local) / "Microsoft" / "Windows" / "Fonts" if local else None


def _font_dirs() -> List[Path]:
    dirs = [Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts", _user_font_dir()]
    return [d for d in dirs if d and d.is_dir()]


def _language(font) -> Optional[str]:
    """'ja' for a Japanese font, 'en' for a Latin one made for no other script, else None."""
    os2 = font.get("OS/2") if "OS/2" in font else None
    if os2 is None or getattr(os2, "version", 0) < 1:
        return None
    pages = os2.ulCodePageRange1
    if pages & (1 << _CP_SYMBOL):
        return None
    has = lambda bit: bool(pages & (1 << bit))
    cmap = font.getBestCmap() or {}
    if has(_CP_JAPANESE):
        if has(_CP_KOREAN) and not has(_CP_CHINESE):
            return None
        return "ja" if all(c in cmap for c in _KANA) else None
    if any(has(b) for b in _CP_CJK) or not has(_CP_LATIN1):
        return None
    if sum(1 for c in range(0x41, 0x7B) if c in cmap) < 52:  # icon fonts
        return None
    if has(_CP_LATIN2):  # pan-European (Arial, Tahoma): other scripts are extras
        return "en"
    other_letters = symbols = 0
    for c in cmap:
        if c < 0x370 or 0xE000 <= c <= 0xF8FF:
            continue
        category = unicodedata.category(chr(c))
        if category.startswith("L") and not unicodedata.name(chr(c), "").startswith("LATIN"):
            other_letters += 1
        elif category == "So":
            symbols += 1
    if other_letters >= _MAX_OTHER_LETTERS or symbols >= _MAX_SYMBOLS:
        return None
    return "en"


def _families_in(path: Path) -> Iterable[tuple]:
    """(display name, every name it answers to, face number, bold, italic, language) per face in the file."""
    from fontTools.ttLib import TTCollection, TTFont

    if path.suffix.lower() in (".ttc", ".otc"):
        fonts = TTCollection(str(path), lazy=True).fonts
    else:
        fonts = [TTFont(str(path), lazy=True, fontNumber=0)]
    for number, font in enumerate(fonts):
        # fsSelection: bit 0 italic, bit 5 bold.
        selection = font["OS/2"].fsSelection if "OS/2" in font else 0
        names = set()
        display = None
        for name_id in _FAMILY_NAME_IDS:
            english = None
            for r in font["name"].names:
                if r.nameID != name_id:
                    continue
                try:
                    text = r.toUnicode().strip()
                except Exception:
                    continue
                if text:
                    names.add(text)
                    if r.platformID == 3 and r.langID == 0x409:
                        english = text
            display = display or english
        if names:
            try:
                language = _language(font)
            except Exception:
                language = None
            yield display or sorted(names)[0], names, number, bool(selection & 0x20), bool(selection & 0x01), language


def _font_files() -> str:
    """What the font folders hold; a font added, removed or replaced changes it."""
    files = [(e.path, e.stat().st_size, e.stat().st_mtime_ns) for d in _font_dirs() for e in os.scandir(d)
             if Path(e.name).suffix.lower() in _FONT_EXTS]
    return hashlib.sha256(json.dumps([_INDEX_VERSION, sorted(files)]).encode("utf-8")).hexdigest()


@lru_cache(maxsize=1)
def _scan() -> tuple:
    """The index of the installed fonts, kept on disk: reading them all takes seconds."""
    from services.projectfiles import font_index_path, read_json_object, write_json_atomic

    try:
        saved_at, files = font_index_path(), _font_files()
        saved = read_json_object(saved_at)
        if saved.get("files") == files:
            return tuple(saved["index"])
    except (OSError, KeyError, TypeError):
        return _read_fonts()
    index = _read_fonts()
    try:
        saved_at.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(saved_at, {"files": files, "index": index}, indent=None)
    except OSError as exc:
        logger.info("Could not save the font index (%s).", exc)
    return index


def _read_fonts() -> tuple:
    index: Dict[str, str] = {}
    faces: Dict[str, list] = {}
    downloaded = set()
    user_dir = _user_font_dir()
    # Every face of a family must agree (Malgun Gothic's Semilight claims Japanese, its others Korean).
    languages: Dict[str, Optional[str]] = {}
    for folder in _font_dirs():
        for path in folder.iterdir():
            if path.suffix.lower() not in _FONT_EXTS:
                continue
            try:
                for display, names, number, bold, italic, language in _families_in(path):
                    if folder == user_dir:
                        downloaded.add(display)
                    for n in names:
                        index.setdefault(n.casefold(), display)
                        faces.setdefault(n.casefold(), []).append((str(path), number, bold, italic))
                    if languages.setdefault(display, language) != language:
                        languages[display] = None
            except Exception as exc:  # one broken font must not hide the rest
                logger.debug("Skipping unreadable font %s: %s", path, exc)
    return (index, faces, {name: lang for name, lang in languages.items() if lang},
            sorted(downloaded, key=str.casefold))


def _index() -> Dict[str, str]:
    return _scan()[0]


def find_font_file(name: str, bold: bool = False, italic: bool = False) -> Optional[Tuple[str, int]]:
    """(file, face number) of the installed face closest to the requested weight and slant, or None."""
    faces = _scan()[1].get((name or "").strip().casefold())
    if not faces:
        return None
    best = min(faces, key=lambda f: (f[2] != bold) + (f[3] != italic))
    return best[0], best[1]


def downloaded_font_families() -> List[str]:
    """Families installed for this user rather than shipped with Windows or Office."""
    return _scan()[3]


def font_languages() -> Dict[str, str]:
    """Display family -> its picker group (see FONT_LANGUAGES); unlisted families have none."""
    return _scan()[2]


def installed_font_families() -> List[str]:
    """Sorted display names, one per family, for the frontend's font picker."""
    return sorted(set(_index().values()), key=str.casefold)


def find_font_family(name: str) -> Optional[str]:
    """The installed family `name` refers to (case/language-insensitive), or None."""
    return _index().get((name or "").strip().casefold())


@lru_cache(maxsize=32)
def font_file(family: str, bold: bool = False) -> Optional[tuple]:
    from fontTools.ttLib import TTCollection, TTFont

    wanted = (family or "").strip().casefold()
    target = 700 if bold else 400
    best = None
    for folder in _font_dirs():
        for path in folder.iterdir():
            if path.suffix.lower() not in _FONT_EXTS:
                continue
            try:
                if path.suffix.lower() in (".ttc", ".otc"):
                    faces = TTCollection(str(path), lazy=True).fonts
                else:
                    faces = [TTFont(str(path), lazy=True, fontNumber=0)]
                for index, face in enumerate(faces):
                    names = {
                        r.toUnicode().strip().casefold()
                        for r in face["name"].names if r.nameID in _FAMILY_NAME_IDS
                    }
                    if wanted not in names:
                        continue
                    weight = face["OS/2"].usWeightClass if "OS/2" in face else 400
                    italic = bool(face["head"].macStyle & 2)
                    score = abs(weight - target) + (1000 if italic else 0)
                    if best is None or score < best[0]:
                        best = (score, str(path), index)
            except Exception as exc:
                logger.debug("Skipping unreadable font %s: %s", path, exc)
    return (best[1], best[2]) if best else None


def resolve_font_family(name: str, fallback: str) -> str:
    if not _index() or find_font_family(name):
        return name
    logger.warning("Font %r is not installed; using %r instead.", name, fallback)
    return fallback
