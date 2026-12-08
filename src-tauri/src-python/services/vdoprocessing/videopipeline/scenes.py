"""The intro, the outro and the finale as `Scene`s (docs/ADDON_PLAN.md Phase 3.2).

Each wraps the step that already makes the clip and answers in `Clip`s, so the pipeline runs them the way a scene
runner will (3.3). The steps keep their own on/off checks (`enable_intro`, `enable_outro`, `enable_finale`) and never
raise: a scene that could not be made returns no clips and the video goes on without it."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from services import tuning
from services.addon_sdk import Clip, SceneContext, ScenePlan


def _clips(path, kind: str) -> list:
    """Clips for one path or a list of paths (none for None)."""
    from .timeline_step import _duration

    paths = [path] if isinstance(path, str) else list(path or [])
    return [Clip(path=p, kind=kind, duration=_duration(p)) for p in paths if p]


def first_path(clips: list) -> Optional[str]:
    return clips[0].path if clips else None


class IntroScene:
    """`ctx.shared`: "seconds" (its length, from the overview voice), "cue_times", "attraction_videos"."""

    def plan(self, ctx: SceneContext) -> ScenePlan:
        return ScenePlan(enabled=ctx.settings.get("enable_intro") is not False)

    def render(self, ctx: SceneContext, plan: ScenePlan) -> list:
        from .intro_step import render_intro_clip

        return _clips(render_intro_clip(
            str(ctx.config_path), duration_sec=ctx.shared.get("seconds"),
            attraction_videos=ctx.shared.get("attraction_videos"), cue_times=ctx.shared.get("cue_times"),
        ), "route")


class OutroScene:
    def plan(self, ctx: SceneContext) -> ScenePlan:
        return ScenePlan(enabled=bool(ctx.settings.get("enable_outro", tuning.DEFAULT_ENABLE_OUTRO)))

    def render(self, ctx: SceneContext, plan: ScenePlan) -> list:
        from .outro_step import render_outro_clip

        return _clips(render_outro_clip(str(ctx.config_path)), "route")


class FinaleScene:
    """The pull-back to the whole route before the outro: there is none without an outro."""

    def plan(self, ctx: SceneContext) -> ScenePlan:
        on = ctx.settings.get("enable_finale", tuning.DEFAULT_ENABLE_FINALE) and ctx.settings.get("enable_outro", tuning.DEFAULT_ENABLE_OUTRO)
        return ScenePlan(enabled=bool(on))

    def render(self, ctx: SceneContext, plan: ScenePlan) -> list:
        from .finale_step import render_finale_clip

        return _clips(render_finale_clip(str(ctx.config_path), force=ctx.force), "route")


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
        return ScenePlan()

    def render(self, ctx: SceneContext, plan: ScenePlan) -> list:
        from .timeline_step import _OVERVIEW_FILENAME

        return _clips([p for p in _route_paths(ctx) if Path(p).name == _OVERVIEW_FILENAME], "overview")


class LegsScene:
    """Every leg piece, in travel order (the attraction clips are placed beside them by the timeline)."""

    def plan(self, ctx: SceneContext) -> ScenePlan:
        return ScenePlan()

    def render(self, ctx: SceneContext, plan: ScenePlan) -> list:
        from .timeline_step import _OVERVIEW_FILENAME

        return _clips([p for p in _route_paths(ctx) if Path(p).name != _OVERVIEW_FILENAME], "route")


def run(scene, ctx: SceneContext) -> list:
    """A scene's clips, or none when it is not part of this video."""
    plan = scene.plan(ctx)
    return scene.render(ctx, plan) if plan.enabled else []
