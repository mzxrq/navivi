"""The intro, the outro and the finale as `Scene`s (docs/ADDON_PLAN.md Phase 3.2).

Each wraps the step that already makes the clip and answers in `Clip`s, so the pipeline runs them the way a scene
runner will (3.3). The steps keep their own on/off checks (`enable_intro`, `enable_outro`, `enable_finale`) and never
raise: a scene that could not be made returns no clips and the video goes on without it."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from services import tuning
from services.addon_sdk import Clip, SceneContext, ScenePlan

from . import scene_list


def _clips(path, kind: str, scene: str) -> list:
    """Clips for one path or a list of paths (none for None), tagged with the scene that made them."""
    from .timeline_step import _duration

    paths = [path] if isinstance(path, str) else list(path or [])
    return [Clip(path=p, kind=kind, duration=_duration(p), scene=scene) for p in paths if p]


def _made(ctx: SceneContext, scene: str, path, kind: str = "route") -> list:
    """The scene's clip: finished (narration, captions, texts) when the earlier stages left their result on the note board
    as `ctx.shared["narration"]` (see `timeline_step.legs_clips`), else bare, as the pipeline still hands the timeline's
    name-based adapter only paths (the runner, docs/superpowers/plans/2026-12-09-clip-runner.md)."""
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

        return _made(ctx, scene_list.INTRO, render_intro_clip(
            str(ctx.config_path), duration_sec=ctx.shared.get("seconds"),
            attraction_videos=ctx.shared.get("attraction_videos"), cue_times=ctx.shared.get("cue_times"),
        ))


class OutroScene:
    def plan(self, ctx: SceneContext) -> ScenePlan:
        return ScenePlan(enabled=bool(ctx.settings.get("enable_outro", tuning.DEFAULT_ENABLE_OUTRO)))

    def render(self, ctx: SceneContext, plan: ScenePlan) -> list:
        from .outro_step import render_outro_clip

        return _made(ctx, scene_list.OUTRO, render_outro_clip(str(ctx.config_path)))


class FinaleScene:
    """The pull-back to the whole route before the outro: there is none without an outro."""

    def plan(self, ctx: SceneContext) -> ScenePlan:
        on = ctx.settings.get("enable_finale", tuning.DEFAULT_ENABLE_FINALE) and ctx.settings.get("enable_outro", tuning.DEFAULT_ENABLE_OUTRO)
        return ScenePlan(enabled=bool(on))

    def render(self, ctx: SceneContext, plan: ScenePlan) -> list:
        from .finale_step import render_finale_clip

        return _made(ctx, scene_list.FINALE, render_finale_clip(str(ctx.config_path), force=ctx.force))


def _route_paths(ctx: SceneContext) -> list:
    """The overview and every leg come out of ONE render (`render_route_video`: the route geometry, the map tile and the
    checkpoint are shared), made by whichever of the two scenes runs first and kept on the note board for the other.
    `ctx.shared["route"]` holds that render's arguments."""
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
    """Every leg piece in travel order with the attraction clips beside the legs that arrive at them.

    `ctx.shared["narration"]` (what the earlier stages made, see `timeline_step.legs_clips`) makes the clips complete:
    their narration, captions, texts and the dissolves between legs. Without it they are bare, as the pipeline still
    hands the timeline's name-based adapter only paths (the runner, docs/superpowers/plans/2026-12-09-clip-runner.md)."""

    def plan(self, ctx: SceneContext) -> ScenePlan:
        return ScenePlan()

    def render(self, ctx: SceneContext, plan: ScenePlan) -> list:
        from .timeline_step import _OVERVIEW_FILENAME, legs_clips

        from .leg_pieces import compute_leg_narration_splits

        paths = [p for p in _route_paths(ctx) if Path(p).name != _OVERVIEW_FILENAME]
        if "narration" in ctx.shared:
            # A leg cut into pieces by a stop-by gets each piece's own target narration (leg_pieces.py), padding the piece
            # first where that narration runs longer; the clips are then made from the padded files.
            narration = ctx.shared["narration"]
            paths, narration["leg_narration_splits"] = compute_leg_narration_splits(
                paths, narration.get("audio_paths"), narration.get("subtitle_paths"), narration.get("waypoints"), str(ctx.project_dir))
            return legs_clips(str(ctx.project_dir), paths, narration)
        return _clips(paths, "route", scene_list.LEGS)


class AttractionsScene:
    """A video per stop photo (ComfyUI/Wan2.2 or the CPU move), made before the route is rendered because the intro and
    the legs read them. They are placed beside the legs that arrive at them, so this scene is not an entry of the
    project's scene list. `ctx.shared["attractions"]`: the narration lengths and paths of the attraction clips."""

    def plan(self, ctx: SceneContext) -> ScenePlan:
        from .helpers import attraction_videos_enabled

        return ScenePlan(enabled=attraction_videos_enabled(ctx.settings))

    def render(self, ctx: SceneContext, plan: ScenePlan) -> list:
        from .attraction_step import render_attraction_videos

        return _clips(render_attraction_videos(str(ctx.config_path), force=ctx.force, **ctx.shared.get("attractions", {})), "attraction", scene_list.LEGS)  # the legs scene holds them


class SubCourseScene:
    """The sub course: its own voice, clips and timeline, added after the main course. It returns no clips: its
    `timeline.json` path goes on the note board as "sub_timeline" and `append_sub_course` merges it.
    shortcut: until the runner places clips itself, the merge stays on the finished timeline file."""

    def plan(self, ctx: SceneContext) -> ScenePlan:
        return ScenePlan()

    def render(self, ctx: SceneContext, plan: ScenePlan) -> list:
        from .helpers import attraction_videos_enabled, skip_rich_media
        from .sub_course_step import render_sub_course

        ctx.shared["sub_timeline"] = render_sub_course(
            str(ctx.config_path), ctx.force, attraction_videos_enabled(ctx.settings), skip_rich_media(ctx.settings))
        return []


def builtin_scene(addon_id: str):
    """A scene that ships as a built-in add-on (`services/addons/builtin/<id>`), made through the registry the way a
    user's would be. A missing or broken one stops the render before any work: the video would silently lack its legs."""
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
