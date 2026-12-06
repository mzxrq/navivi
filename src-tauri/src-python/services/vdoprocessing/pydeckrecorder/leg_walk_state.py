"""What the walk loop and the walker-frame drawing share (leg_walk.py), kept as one object instead of
closure names rebound with `nonlocal`."""
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class WalkState:
    camera: tuple                                           # (lon, lat, zoom) now: hops move it after a stop-by
    banner_pass: List[int] = field(default_factory=list)    # the frame that reaches each stop-by, in order
    ring_at: Dict[int, List[Dict]] = field(default_factory=dict)  # {frame: quiet places to ring when reached}
    passed: int = 0                                         # stop-bys the next-stop card has turned past
    crashed: bool = False                                   # set when ffmpeg dies mid-walk
    last_png: Optional[bytes] = None                        # the last walking frame drawn
