# Notes: .agents/pymap/services/localization/cues.md

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

CUE_RE = re.compile(r"\{(start|arrive|end|distance|route|extras|closed|permit|scene|next|/slow|/fast|/stop|slow|fast|stop|at \d+(?:\.\d+)?%|at \d+|walk on \d+(?:\.\d+)?|/view|view wait slow:[^{}]+|view wait slow|view wait:[^{}]+|view:[^{}]+|view wait|view|/turn|turn wait|turn|open|close|photo:[^{}]+|goPre\d+|go|\d+)\}")


@dataclass(frozen=True)
class Cue:
    tag: str
    char_index: int  # offset into the CLEAN text: the cue sits right before this char


class _CueScan:
    """The cues found so far while strip_cues walks a script, with the counters that number repeated tags."""

    def __init__(self) -> None:
        self.cues: List[Cue] = []
        self.stop: Optional[str] = None  # the last {n}: a {go} ends that stop's description
        self.scene = 1
        self.photos = 0
        self.nexts = 0
        self.visits: Dict[str, int] = {}  # how often each {n} has been said
        self.cards = {"view": 0, "turn": 0, "slow": 0, "fast": 0, "stop": 0, "at": 0}  # {view} street views, {turn} automatic turn photos

    def add(self, tag: str, length: int) -> None:
        """Records the cue for `tag`, which sits right before character `length` of the clean text."""
        cues, cards = self.cues, self.cards
        if tag.isdigit():
            visit = self.visits[tag] = self.visits.get(tag, 0) + 1
            if visit > 1:
                tag = f"{tag}#{visit}"
            self.stop = tag
        if tag.startswith("photo:"):
            self.photos += 1
            cues.append(Cue(f"photo{self.photos}:{tag[6:].strip()}", length))
        elif tag.partition(":")[0] in ("view", "view wait", "view wait slow", "turn", "turn wait"):
            tag, _, name = tag.partition(":")
            kind = tag.split()[0]
            cards[kind] += 1
            cues.append(Cue(f"{kind}{cards[kind]}", length))
            if " wait" in tag:
                cues.append(Cue(f"{kind}wait{cards[kind]}", length))
            if tag.endswith(" slow"):  # {view wait slow}: the walker slows down into the spot
                cues.append(Cue(f"{kind}waitslow{cards[kind]}", length))
            if name.strip():  # {view:X}: the street view named X
                cues.append(Cue(f"{kind}name{cards[kind]}:{name.strip()}", length))
        elif tag.startswith("walk on "):  # {walk on 6}: the leg walks on 6 s after its voice ends (leg_walk_plan)
            cues.append(Cue("walkon:" + tag[8:], length))
        elif tag.startswith("at "):  # {at N}: the walker must be at the leg's Nth turn here (pedestrian._at_points_plan)
            cards["at"] += 1
            cues.append(Cue(f"at{cards['at']}:{tag[3:]}", length))
        elif tag in ("slow", "fast", "stop"):  # leg pace spans: slow1 … slowend1 (see narration_step.pace_spans)
            cards[tag] += 1
            cues.append(Cue(f"{tag}{cards[tag]}", length))
        elif tag in ("/view", "/turn", "/slow", "/fast", "/stop"):
            kind, n = tag[1:], cards[tag[1:]]
            if n and all(c.tag != f"{kind}end{n}" for c in cues):
                cues.append(Cue(f"{kind}end{n}", length))
        elif tag == "next":
            self.nexts += 1
            cues.append(Cue(f"next{self.nexts}", length))
        elif tag == "scene":
            self.scene += 1
            cues.append(Cue(f"scene{self.scene}", length))
        elif tag != "go":
            cues.append(Cue(tag, length))
        elif self.stop is not None:
            cues.append(Cue("go" + self.stop, length))


def strip_cues(text: Optional[str]) -> Tuple[str, List[Cue]]:
    """Returns (spoken text without tags, cues in order)."""
    if not text:
        return "", []
    parts: List[str] = []
    scan = _CueScan()
    length = 0
    pos = 0
    last = ""  # the last character kept
    for match in CUE_RE.finditer(text):
        piece = text[pos:match.start()]
        parts.append(piece)
        length += len(piece)
        last = piece[-1:] or last
        scan.add(match.group(1), length)
        pos = match.end()
        # "pass {1} Katsuragi": a tag between two spaces takes one with it, or the voice reads a double space.
        if last == " " and text[pos:pos + 1] == " ":
            pos += 1
    parts.append(text[pos:])
    clean = "".join(parts)
    return clean, _close_views(clean, scan.cues)


def _close_views(clean: str, cues: List[Cue]) -> List[Cue]:
    tags = {c.tag for c in cues}
    for cue in [c for c in cues if re.fullmatch(r"(view|turn|slow|fast|stop)\d+", c.tag)]:
        kind = cue.tag.rstrip("0123456789")
        end_tag = kind + "end" + cue.tag[len(kind):]
        if end_tag not in tags:
            end = next((i + 1 for i in range(cue.char_index, len(clean)) if clean[i] in "。！？!?."), len(clean))
            cues.append(Cue(end_tag, end))
    return cues


def clean_text(text: Optional[str]) -> str:
    return strip_cues(text)[0]


def cue_tags(text: Optional[str]) -> List[str]:
    return [c.tag for c in strip_cues(text)[1]]


_SENTENCE_END_CHARS = "。！？!?.\n"


def tags_at_sentence_start(text: Optional[str]) -> List[str]:
    clean, cues = strip_cues(text)
    return [c.tag for c in cues if c.char_index == 0 or clean[c.char_index - 1] == "\n"]


def cue_times(
    cues: List[Cue],
    clean: str,
    duration_seconds: float,
    pauses: Optional[List[Dict[str, float]]] = None,
) -> Dict[str, float]:
    if not cues:
        return {}
    from services.localization.subtitle import SpeakingTimelineMapper

    total_chars = max(1, len(clean))
    mapper = SpeakingTimelineMapper(duration_seconds, pauses or [])
    times: Dict[str, float] = {}
    for cue in cues:
        char_index = cue.char_index
        if mapper.total_speaking_time <= 0:
            times.setdefault(cue.tag, duration_seconds * char_index / total_chars)
            continue
        speaking = mapper.total_speaking_time * (char_index / total_chars)
        _, reached = mapper.allocate([speaking])[0]
        at_boundary = char_index == 0 or clean[char_index - 1] in _SENTENCE_END_CHARS
        if cue.tag.startswith("go") or at_boundary:
            reached = _snap_to_pause_end(reached, pauses or [])
        times.setdefault(cue.tag, reached)
    return times


# A {go} is at most this far from the pause it is snapped to.
GO_SNAP_SECONDS = 1.0


def _snap_to_pause_end(seconds: float, pauses: List[Dict[str, float]]) -> float:
    near = [
        p for p in pauses
        if p.get("start", 0.0) - GO_SNAP_SECONDS <= seconds <= p.get("end", 0.0) + GO_SNAP_SECONDS
    ]
    if not near:
        return seconds
    best = min(near, key=lambda p: min(abs(seconds - p["start"]), abs(seconds - p["end"])))
    return float(best["end"])
