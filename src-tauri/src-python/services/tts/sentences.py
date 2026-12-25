# Notes: .agents/pymap/services/tts/sentences.md

import hashlib
import itertools
import json
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from services import tuning
from services.localization.sentence_split import SENTENCE_END
from services.logger.logger import setup_logger
from services.projectfiles import write_json_atomic

logger = setup_logger("Sentences")

Piece = Tuple[str, float, float]


def _note(audio_path) -> Path:
    return Path(str(audio_path) + ".sentences.json")


def _digest(audio_path) -> str:
    return hashlib.blake2b(Path(audio_path).read_bytes(), digest_size=16).hexdigest()


def write(audio_path, pieces: List[Piece]) -> None:
    """Keeps where each recorded piece of the text is in its file."""
    try:
        write_json_atomic(_note(audio_path), {
            "audio": _digest(audio_path),
            "pieces": [{"text": text, "start": round(start, 3), "end": round(end, 3)} for text, start, end in pieces],
        })
    except OSError as exc:  # the starts are then found from the pauses
        logger.warning("Could not keep where the sentences of %s are: %s", Path(audio_path).name, exc)


def _recorded(audio_path) -> List[Piece]:
    try:
        note = json.loads(_note(audio_path).read_text(encoding="utf-8"))
        if note["audio"] == _digest(audio_path):
            return [(p["text"], float(p["start"]), float(p["end"])) for p in note["pieces"]]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return []


def _split(text: str) -> List[str]:
    """The sentences of `text`, which joined are `text`."""
    out: List[str] = []
    for part in SENTENCE_END.split(text):
        if out and not part.strip():
            out[-1] += part
        elif part:
            out.append(part)
    return out


def _starts_in(piece: Piece, offsets: List[int], pauses: List[dict]) -> Optional[List[float]]:
    """Where the sentences starting at characters `offsets` of a piece start; None if one of them is not after a pause."""
    from services.localization.cues import Cue, cue_times

    text, start, end = piece
    inside = [{**p, "start": p["start"] - start, "end": p["end"] - start} for p in pauses if p["start"] >= start and p["end"] <= end]
    times = cue_times([Cue(str(i), i) for i in offsets], text, end - start, inside)
    found = [times[str(i)] for i in offsets]
    ends = {round(p["end"], 3) for p in inside if p["end"] < end - start - 0.01}
    return [start + t for t in found] if all(round(t, 3) in ends for t in found) else None


def _starts(pieces: List[Piece], sentences: List[str], pauses: List[dict]) -> Optional[List[float]]:
    begins = list(itertools.accumulate((len(s) for s in sentences), initial=0))[:-1]
    out: List[float] = []
    at = 0
    for piece in pieces:
        offsets = [b - at for b in begins if at <= b < at + len(piece[0])]
        inner = [o for o in offsets if o]
        found = _starts_in(piece, inner, pauses) if inner else []
        if found is None:
            return None
        out += ([piece[1]] if 0 in offsets else []) + found
        at += len(piece[0])
    return out if len(out) == len(sentences) and all(b - a > 0.2 for a, b in zip(out, out[1:])) else None


def _kept_pieces(audio_path, spoken: List[str]) -> List[List[int]]:
    """Which pieces of `pieces.json` (voice_pieces.py) each sentence is in; [] when they are of another text."""
    from services.tts import voice_pieces
    from services.vdoprocessing.videopipeline.audio_step import pieces_dir

    kept = [p["text"] for p in voice_pieces.listing(pieces_dir(Path(audio_path).parents[2], audio_path))]
    if "".join(kept) != "".join(spoken):
        return []
    spans = [list(itertools.accumulate((len(x) for x in texts), initial=0)) for texts in (kept, spoken)]
    pieces, sentences = (list(zip(s, s[1:])) for s in spans)
    return [[i for i, (a, b) in enumerate(pieces) if a < end and b > start] for start, end in sentences]


def read(audio_path, words: str = "") -> List[Dict[str, Any]]:
    """[{text, start, end, pieces?}] in seconds of the file, or [] when they are fewer than two or cannot be told apart.
    `words`: the text as people read it, shown in place of the spoken one when it has as many sentences."""
    from services.tts.audio_processor import AudioProcessor

    try:
        pieces = _recorded(audio_path)
        spoken = _split("".join(p[0] for p in pieces) or Path(str(audio_path) + ".txt").read_text(encoding="utf-8"))
        if len(spoken) < 2:
            return []
        heard = AudioProcessor(Path(audio_path).parent).analyze_pauses(str(audio_path))
    except (OSError, EOFError, wave.Error, ValueError):
        return []
    duration, pauses = heard["duration_seconds"], heard["pauses"]
    starts = _starts(pieces or [("".join(spoken), 0.0, duration)], spoken, pauses)
    if starts is None:
        return []
    # Where one stops and the next starts: as recorded, else a pause less the silence every recorded piece keeps at its edges.
    keep = tuning.TTS_EDGE_SILENCE_KEEP_SECONDS
    gaps = {round(b[1], 3): (a[2], b[1]) for a, b in zip(pieces, pieces[1:])}
    found = {round(p["end"], 3): (p["start"] + keep, p["end"] - keep) for p in pauses}
    last = pieces[-1][2] if pieces else found.get(round(duration, 3), (duration,))[0]
    between = [gaps.get(round(s, 3)) or found.get(round(s, 3), (s, s)) for s in starts[1:]]
    starts, ends = [starts[0], *(b for _, b in between)], [*(a for a, _ in between), last]
    shown = _split(words)
    texts = shown if len(shown) == len(spoken) else spoken
    kept = _kept_pieces(audio_path, spoken)
    return [
        {"text": text.strip(), "start": round(start, 3), "end": round(end, 3), **({"pieces": kept[i]} if kept else {})}
        for i, (text, start, end) in enumerate(zip(texts, starts, ends))
    ]
