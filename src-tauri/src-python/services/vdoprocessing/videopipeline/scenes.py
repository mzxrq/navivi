# Notes: .agents/pymap/services/vdoprocessing/videopipeline/scenes.md

from __future__ import annotations

from pathlib import Path
from typing import Optional

from services import render_timings, tuning
from services.addon_sdk import Clip, SceneContext, ScenePlan

from . import scene_list


def _clips(path, kind: str, scene: str) -> list:
    """Clips for one path or a list of paths (none for None), tagged with the scene that made them."""
    from .timeline_step import _duration

    paths = [path] if isinstance(path, str) else list(path or [])
    return [Clip(path=p, kind=kind, duration=_duration(p), scene=scene) for p in paths if p]


def _made(ctx: SceneContext, scene: str, path, kind: str = "route") -> list:
    if "narration" in ctx.shared:
        from .timeline_step import scene_clips

        return scene_clips(scene, str(ctx.project_dir), path, ctx.shared["narration"])
    return _clips(path, kind, scene)


def first_path(clips: list) -> Optional[str]:
    return clips[0].path if clips else None


class IntroScene:
    """`ctx.shared`: "seconds" (its length, from the overview voice), "cue_times", "attraction_videos"."""

    def plan(self, ctx: SceneContext) -> ScenePlan:
        return ScenePlan(enabled=ctx.settings.get("enable_intro") is not False)

    def render(self, ctx: SceneContext, plan: ScenePlan) -> list:
        from .intro_step import render_intro_clip

        with render_timings.piece("intro", name="intro") as timed:
            path = render_intro_clip(
                str(ctx.config_path), duration_sec=ctx.shared.get("seconds"),
                attraction_videos=ctx.shared.get("attraction_videos"), cue_times=ctx.shared.get("cue_times"),
            )
            if path:
                timed.video(path)
        return _made(ctx, scene_list.INTRO, path)


class OutroScene:
    def plan(self, ctx: SceneContext) -> ScenePlan:
        return ScenePlan(enabled=bool(ctx.settings.get("enable_outro", tuning.DEFAULT_ENABLE_OUTRO)))

    def render(self, ctx: SceneContext, plan: ScenePlan) -> list:
        from .outro_step import render_outro_clip

        return _made(ctx, scene_list.OUTRO, render_outro_clip(str(ctx.config_path), force=ctx.force))


class FinaleScene:
    """The pull-back to the whole route before the outro: there is none without an outro."""

    def plan(self, ctx: SceneContext) -> ScenePlan:
        on = ctx.settings.get("enable_finale", tuning.DEFAULT_ENABLE_FINALE) and ctx.settings.get("enable_outro", tuning.DEFAULT_ENABLE_OUTRO)
        return ScenePlan(enabled=bool(on))

    def render(self, ctx: SceneContext, plan: ScenePlan) -> list:
        from .finale_step import render_finale_clip

        return _made(ctx, scene_list.FINALE, render_finale_clip(str(ctx.config_path), force=ctx.force))


def _route_paths(ctx: SceneContext) -> list:
    if "route_paths" not in ctx.shared:
        from .render_step import render_route_video

        ctx.shared["route_paths"] = render_route_video(**ctx.shared["route"])
    return ctx.shared["route_paths"]


class OverviewScene:
    """The overview clip. shortcut: its Clip lengths are as rendered; the legs' narration padding (leg_pieces) comes after."""

    def plan(self, ctx: SceneContext) -> ScenePlan:
        # The overview voice starts on the intro when the run gave it a start time and there is an intro clip.
        narration = ctx.shared.get("narration") or {}
        return ScenePlan(narration_starts_in_previous=narration.get("overview_voice_start") is not None and bool(narration.get("intro_path")))

    def render(self, ctx: SceneContext, plan: ScenePlan) -> list:
        from .timeline_step import _OVERVIEW_FILENAME

        [path] = [p for p in _route_paths(ctx) if Path(p).name == _OVERVIEW_FILENAME] or [None]
        return _made(ctx, scene_list.OVERVIEW, path, "overview")


class LegsScene:

    def plan(self, ctx: SceneContext) -> ScenePlan:
        return ScenePlan()

    def render(self, ctx: SceneContext, plan: ScenePlan) -> list:
        from .timeline_step import _OVERVIEW_FILENAME, legs_clips

        from .leg_pieces import compute_leg_narration_splits

        paths = [p for p in _route_paths(ctx) if Path(p).name != _OVERVIEW_FILENAME]
        if "narration" in ctx.shared:
            narration = ctx.shared["narration"]
            paths, narration["leg_narration_splits"] = compute_leg_narration_splits(
                paths, narration.get("audio_paths"), narration.get("subtitle_paths"), narration.get("waypoints"), str(ctx.project_dir))
            return legs_clips(str(ctx.project_dir), paths, narration)
        return _clips(paths, "route", scene_list.LEGS)


class AttractionsScene:

    def plan(self, ctx: SceneContext) -> ScenePlan:
        from .helpers import attraction_videos_enabled

        return ScenePlan(enabled=attraction_videos_enabled(ctx.settings))

    def render(self, ctx: SceneContext, plan: ScenePlan) -> list:
        from .attraction_step import render_attraction_videos

        return _clips(render_attraction_videos(str(ctx.config_path), force=ctx.force, **ctx.shared.get("attractions", {})), "attraction", scene_list.LEGS)  # the legs scene holds them


class SubCourseScene:

    def plan(self, ctx: SceneContext) -> ScenePlan:
        return ScenePlan()

    def render(self, ctx: SceneContext, plan: ScenePlan) -> list:
        from .helpers import attraction_videos_enabled, skip_rich_media
        from .sub_course_step import render_sub_course

        with render_timings.naming("sub:"):
            ctx.shared["sub_timeline"] = render_sub_course(
                str(ctx.config_path), ctx.force, attraction_videos_enabled(ctx.settings), skip_rich_media(ctx.settings))
        return []


def builtin_scene(addon_id: str):
    from services import addons
    from services.addons.loader import load

    manifest = addons.found().addons.get(addon_id)
    if manifest is None or manifest.kind != "scene" or addons.BUILTIN_DIR not in manifest.folder.parents:
        raise RuntimeError(f"The built-in '{addon_id}' scene is missing from this install.")
    scene = load(manifest)()
    if not (callable(getattr(scene, "plan", None)) and callable(getattr(scene, "render", None))):
        raise RuntimeError(f"The built-in '{addon_id}' scene has no plan and render.")
    return scene


def run(scene, ctx: SceneContext) -> list:
    """A scene's clips, or none when it is not part of this video."""
    plan = scene.plan(ctx)
    return scene.render(ctx, plan) if plan.enabled else []
