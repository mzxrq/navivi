"""The interfaces, as `typing.Protocol`s: an add-on's class needs the methods, not a base class to inherit."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol, runtime_checkable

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
