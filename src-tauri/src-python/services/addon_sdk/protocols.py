"""The interfaces, as `typing.Protocol`s: an add-on's class needs the methods, not a base class to inherit."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, Protocol, runtime_checkable

API_VERSION = 1  # raised only by a breaking change; the core keeps the old one for one release (plan, Phase 6.3)


class Progress(Protocol):
    def show(self, text: str) -> None:
        """One line of status for the render log."""


class Context(Protocol):
    """The only part of the app an add-on sees. It holds no project, no `JobConfigManager` and no `tuning`."""

    work_dir: Path  # an empty folder of the add-on's own; anything left there may be deleted after the run
    settings: dict[str, Any]  # this add-on's settings for the project, already checked against its manifest schema
    progress: Progress

    def cancelled(self) -> bool:
        """True once the user stopped the render; long work checks it between steps."""


@runtime_checkable
class VoiceEngine(Protocol):
    """A narration voice. The class named by `entry` is called as `Engine(output_dir=Path, settings=dict)`.

    This is the shape the built-in clients already have (services/tts/clients.py), so they satisfy it unchanged."""

    bypass_cache: bool  # the core sets it to ask for a fresh take instead of a remembered one

    async def generate_speech(self, text: str, output_filename: str | None = None) -> str:
        """Speaks `text` into a WAV file in `output_dir` (a name of its own when none is given); returns its path."""

    def stop_server(self) -> None:
        """Frees what the engine holds, GPU memory above all. Called between stages, and safe to call twice."""


@runtime_checkable
class ClipEffect(Protocol):
    """A photo effect: turns one photo into a clip. The class named by `entry` is called with no arguments.

    The core calls it once per photo, never per frame. The result is cached under the add-on's id, its
    `renderVersion`, its settings and the photo's bytes, so the output has to depend on nothing else."""

    def render(self, photo: Path, seconds: float, out: Path, ctx: Context) -> Path:
        """Writes an MP4 of about `seconds` to `out` and returns it."""


@dataclass
class Clip:
    """One piece of the finished video, as the timeline needs it and nothing more (docs/ADDON_PLAN.md section 4.4).

    Everything about the clip is already worked out by whoever made it: its length, its narration and where that starts,
    its captions and its on-screen texts. Captions (`subtitles`) and `texts` are seconds from the clip's own start; the
    timeline shifts them to where the clip lands. `kind` says what it is ("route", "overview", "attraction" today)."""

    path: str  # the file the video plays
    kind: str
    duration: float  # seconds
    audio_path: Optional[str] = None  # the narration
    audio_offset: float = 0.0  # seconds into the clip the narration starts
    subtitle_path: Optional[str] = None
    subtitles: list = field(default_factory=list)  # [{"start", "end", "text"}]
    texts: list = field(default_factory=list)  # on-screen text items
    extra_audio_path: Optional[str] = None  # a second sound beside the narration (the user's footage sound)
    extra_audio_volume: Optional[float] = None
    audio_start: Optional[float] = None  # timeline seconds a narration that is not tied to its clip starts at
    fade_into_next_seconds: float = 0.0  # a dissolve into the next clip; 0 is a cut
    scene: Optional[str] = None  # id of the scene that made the clip; written to timeline.json when set
    cards: list = field(default_factory=list)  # a clean leg's card layers (timeline_step._leg_cards)
    clip_start: Optional[float] = None  # seconds into the leg's card trace where this clip begins


@dataclass
class Track:
    """What a track file holds."""

    points: list  # [(lat, lon, elevation in metres or None, ISO time or None)] in travel order
    waypoints: list = field(default_factory=list)  # the file's named places: [{"lat", "lon", "name"}]


class ImportContext(Context, Protocol):
    def tool(self, name: str) -> Optional[Path]:
        """A program the app ships ("gpsbabel"); None when the name is unknown or the program is not there."""


@runtime_checkable
class Importer(Protocol):
    """Reads one kind of track file. The class named by `entry` is called with no arguments."""

    extensions: tuple[str, ...]  # lower case, with the dot

    def read(self, path: Path, ctx: ImportContext) -> Track:
        """The track in the file; raises when it cannot be read."""


@runtime_checkable
class ScriptWriter(Protocol):
    """A language model that words the narration. The class named by `entry` is called with no arguments.

    The core builds the prompt (route facts and language included) and checks the answer."""

    def write(self, prompt: str, max_chars: int, ctx: Context) -> Optional[str]:
        """The passage for `prompt`, aiming at `max_chars`; None when the model gives nothing."""


@dataclass
class ScenePlan:
    """What a scene says before it renders: cheap to make, so the run can list its scenes and skip the unused ones."""

    enabled: bool = True
    # True when this scene's narration begins in the clip before it (the overview voice starts on the intro).
    narration_starts_in_previous: bool = False


@dataclass
class SceneContext:
    """What a scene is given to read; nothing else of the app. `shared` is a small note board the run fills for the
    scenes that need an earlier scene's result (the intro's length and cue times come from the overview voice)."""

    project_dir: Path
    config_path: Path
    settings: dict[str, Any]
    force: bool = False
    shared: dict[str, Any] = field(default_factory=dict)


class Scene(Protocol):
    """One part of the video, in the order the project lists. The class named by `entry` is called with no arguments."""

    def plan(self, ctx: SceneContext) -> ScenePlan:
        """Whether this scene is part of this video, without rendering anything."""

    def render(self, ctx: SceneContext, plan: ScenePlan) -> list[Clip]:
        """The scene's clips in play order; none when the scene could not be made (a scene is never a hard failure)."""
