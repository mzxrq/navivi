"""The intro, the outro and the finale as `Scene`s (docs/ADDON_PLAN.md Phase 3.2).

Each wraps the step that already makes the clip and answers in `Clip`s, so the pipeline runs them the way a scene
runner will (3.3). The steps keep their own on/off checks (`enable_intro`, `enable_outro`, `enable_finale`) and never
raise: a scene that could not be made returns no clips and the video goes on without it."""

from __future__ import annotations

from typing import Callable, Optional

from services import tuning
from services.addon_sdk import Clip, SceneContext, ScenePlan


def _clips(path: Optional[str], kind: str) -> list:
    if not path:
        return []
    from .timeline_step import _duration

    return [Clip(path=path, kind=kind, duration=_duration(path))]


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


def run(scene, ctx: SceneContext) -> list:
    """A scene's clips, or none when it is not part of this video."""
    plan = scene.plan(ctx)
    return scene.render(ctx, plan) if plan.enabled else []
