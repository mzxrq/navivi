"""Joins the scenes' finished clips into the video (docs/superpowers/plans/2026-12-09-clip-runner.md, slice 4).

The scenes make their clips (`timeline_step.scene_clips` / `legs_clips`); this only puts them in play order and sets the
dissolves between scenes from each clip's `scene` tag, then hands them to `build_timeline_from_clips`. It renders nothing."""

from __future__ import annotations

from typing import Optional

from services import tuning
from services.addon_sdk import Clip

from . import scene_list


def assemble(clips: list[Clip]) -> list[Clip]:
    """The clips in play order (the caller's order) with the dissolves between scenes set. Dissolves inside the legs
    scene were set when its clips were made (`timeline_step._leg_dissolves`); these overwrite them where a scene ends."""
    for k in range(len(clips) - 1):
        here, there = clips[k], clips[k + 1]
        if here.scene == scene_list.INTRO and there.scene == scene_list.OVERVIEW:
            here.fade_into_next_seconds = tuning.OVERVIEW_FADE_IN_SECONDS
        # The goodbye dissolves into the outro card instead of cutting to it; the finale, a pull-back to the whole route, cuts.
        if there.scene == scene_list.OUTRO and here.scene != scene_list.FINALE:
            here.fade_into_next_seconds = tuning.ENDING_FADE_SECONDS
    if clips and clips[0].scene == scene_list.OUTRO:
        _clear_title_fade_in(clips[0])  # nothing before it: its title box does not fade in from a previous clip
    return clips


def _clear_title_fade_in(clip: Clip) -> None:
    """`scene_clips` makes the outro's title box fade in as if a clip came before it (the outro's own `has_previous`)."""
    for item in clip.texts:
        box = item.get("box")
        if isinstance(box, dict) and "fade_in" in box:
            item["box"] = {k: v for k, v in box.items() if k != "fade_in"}


def in_order(clips_by_scene: dict[str, list[Clip]], scene_ids: tuple) -> list[Clip]:
    """The clips of the scenes in the order the project's scene list gives them (scenes with no clip are skipped)."""
    return [clip for scene in scene_ids for clip in clips_by_scene.get(scene) or []]


def build(clips_by_scene: dict[str, list[Clip]], scene_ids: tuple, project_dir: str, timeline_path: Optional[str] = None) -> str:
    """Writes timeline.json for the scenes' clips: `in_order`, `assemble`, `page_compose.compose` (only when the project
    has layout sections), then `build_timeline_from_clips`."""
    from .timeline_step import build_timeline_from_clips

    from .page_compose import compose

    clips = assemble(in_order(clips_by_scene, scene_ids))
    return build_timeline_from_clips(compose(clips, project_dir), project_dir, timeline_path)
