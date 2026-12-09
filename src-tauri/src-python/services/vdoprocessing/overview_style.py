"""What an overview style is, and the registry the renderer picks one from.

This is an internal interface, not part of services/addon_sdk: a style renders with the app's own objects
(WalkOverview, _OverviewJob, the storyboard), and the SDK may import nothing from the app. The three built-in styles are
thin wrappers that call the renderers that were always there; a style's look and timing stay data in its storyboard
(addons/builtin/<id>/storyboard.json). Third-party styles are not loaded (no security design yet), so the registry holds built-ins only.

`style_for(config)` keeps the old rule: a storyboard with `traced_route` is rendered by the course renderer, any other by
the walk one (map is the walk renderer with its storyboard's leg cards), so a "storyboard" add-on that overrides a
built-in id still renders the way its own file says.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, Optional, Protocol, Tuple, runtime_checkable

from services.vdoprocessing.storyboard import Storyboard, for_config as storyboard_for, of as storyboard_of

if TYPE_CHECKING:
    from services.vdoprocessing.spatial_renderer.overview import WalkOverview

Cue = Tuple[str, str]  # (the word as written in a script, what it does)

_START = ("{start}", "The walk begins moving here")
_ARRIVE = ("{arrive}", "Nearly at the stop")
_END = ("{end}", "The stop is reached here")
_N = ("{n}", "Stop number n is reached here (say it again for the stop that returns there)")
_GO = ("{go}", "The description of the stop before it ends here; the walker heads on")
_DISTANCE = ("{distance}", "The closing line's distance summary ends here")
_CLOSED = ("{closed}", "The closed places appear (after the stop-bys)")
_EXTRAS = ("{extras}", "The stop-bys appear on the map")
_PERMIT = ("{permit}", "A stop-by with a permit note is shown with its note")
_SCENE = ("{scene}", "The text-led opening cuts to its next scene")


@runtime_checkable
class OverviewStyle(Protocol):
    id: str
    name: str
    traced_route: bool  # which renderer draws it: the course trace (True) or the walk (False)

    def storyboard(self) -> Storyboard:
        """The style's own config file (its flags and beat timings), as data."""

    def cues(self) -> Tuple[Cue, ...]:
        """The cue words a script of this style understands, each with a short description."""

    def render(self, walk: "WalkOverview", job: Any, active_popups: list, route_avoid_points: list,
               route_obstacle_arr: Any, recap_obstacle_arr: Any) -> str:
        """Renders the overview from what `WalkOverview.render_overview` resolved; returns the video path."""


class _Builtin:
    traced_route = False
    _cues: Tuple[Cue, ...] = ()
    id = name = ""

    def storyboard(self) -> Storyboard:
        return storyboard_of(self.id)

    def cues(self) -> Tuple[Cue, ...]:
        return self._cues


class CourseStyle(_Builtin):
    id, name, traced_route = "course", "Whole route first", True
    _cues = (_START, _ARRIVE, _END, _N, _GO, _DISTANCE, _EXTRAS, _CLOSED, _PERMIT, _SCENE)

    def render(self, walk, job, active_popups, route_avoid_points, route_obstacle_arr, recap_obstacle_arr):
        return walk.renderer.course._render_course_overview(
            job.current_bg, job.w, job.h, job.fps, job.points, job.smooth_path, job.mode_breakpoints,
            job.cum_smooth_dist, job.total_smooth_dist, active_popups, route_obstacle_arr, job.summary,
            job.overview_path, bounding_box=job.bounding_box, preview_only=job.preview_recap_only,
        )


class WalkStyle(_Builtin):
    id, name = "walk", "Walk"
    _cues = (_START, _ARRIVE, _END, _N, _GO, _DISTANCE, _CLOSED)

    def render(self, walk, job, active_popups, route_avoid_points, route_obstacle_arr, recap_obstacle_arr):
        return walk._ov_render_walk_video(job, active_popups, route_avoid_points, route_obstacle_arr, recap_obstacle_arr)


class MapStyle(WalkStyle):
    """The walk renderer; what makes it the map overview is its storyboard (leg cards)."""
    id, name = "map", "Map"


REGISTRY: Dict[str, OverviewStyle] = {s.id: s for s in (CourseStyle(), WalkStyle(), MapStyle())}


def get(style_id: Optional[str]) -> Optional[OverviewStyle]:
    return REGISTRY.get(style_id or "")


def style_for(config: Dict[str, Any]) -> OverviewStyle:
    """The style that renders a run's overview."""
    traced = storyboard_for(config).traced_route
    style = get(config.get("overview_style"))
    if style is not None and style.traced_route == traced:
        return style
    return REGISTRY["course" if traced else "walk"]


def cues_reply(style_id: Optional[str]) -> Dict[str, Any]:
    """The `overview_cues` mode's answer; an unknown id is an error, not walk (the caller asked for that style)."""
    style = get(style_id)
    if style is None:
        return {"success": False, "error": f"unknown overview style: {style_id!r}"}
    return {"success": True, "cues": [{"word": w, "description": d} for w, d in style.cues()]}
