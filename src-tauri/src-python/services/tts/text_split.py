# Notes: .agents/pymap/services/tts/text_split.md
"""Splits a narration text into chunks short enough for one TTS request."""

from __future__ import annotations

import re
from typing import List, Tuple

from services import tuning
from services.localization.sentence_split import SENTENCE_END

_CLAUSE_END = re.compile(r"(?<=[、，,])")


def _cut_to_chars(piece: str, max_chars: int) -> List[str]:
    if len(piece) <= max_chars:
        return [piece]
    out, cur = [], ""
    for clause in (c for c in _CLAUSE_END.split(piece) if c):
        while len(clause) > max_chars:  # no comma to cut at
            if cur:
                out.append(cur)
                cur = ""
            out.append(clause[:max_chars])
            clause = clause[max_chars:]
        if cur and len(cur) + len(clause) > max_chars:
            out.append(cur)
            cur = ""
        cur += clause
    if cur:
        out.append(cur)
    return out


def chunk_limits(text: str) -> Tuple[int, int]:
    """(max, min) characters per TTS request: about 15 s of speech in the text's own script."""
    from services.localization.localization import is_japanese

    if is_japanese(text):
        return tuning.TTS_MAX_CHUNK_CHARS, tuning.TTS_MIN_CHUNK_CHARS
    return tuning.TTS_MAX_CHUNK_CHARS_LATIN, tuning.TTS_MIN_CHUNK_CHARS_LATIN


def split_text_for_tts(text: str, max_chars: int, min_chars: int = 0) -> List[str]:
    text = text or ""
    if len(text) <= max_chars:
        return [text] if text else []

    chunks, cur = [], ""
    for sentence in (s for s in SENTENCE_END.split(text) if s):
        for piece in _cut_to_chars(sentence, max_chars):
            if cur and len(cur) + len(piece) > max_chars:
                chunks.append(cur)
                cur = ""
            cur += piece
        if len(cur) >= min_chars:
            chunks.append(cur)
            cur = ""
    if cur:
        chunks.append(cur)
    if min_chars and len(chunks) >= 2 and len(chunks[-1]) < min_chars:
        tail = chunks.pop()  # NOTE: chunks[-2] after pop() is chunks[-1] before it - grab the tail first
        chunks[-1] += tail
    return chunks
