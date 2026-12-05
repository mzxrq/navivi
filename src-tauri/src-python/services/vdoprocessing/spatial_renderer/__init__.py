"""Spatial Renderer Service — proximity-based triggering for the legacy
overview and waypoint maps, split by concern:

- base.py: __init__, mode-speed config, job-config/heading helpers (_SpatialRendererBase)
- pins.py: waypoint pin coloring and drawing (PinPainter, held as self.pins)
- card_layout.py: where the photo cards go (CardLayout, `self.layout`), with pill_lattice.py / pill_slots.py
  (`layout.pills`, `layout.slots`), layout_geometry.py and layout_spaces.py
- card_stage.py: baked pop-ups over time and the recap frame (CardStage, `self.stage`)
- transitions.py: cut/fade + blur-out transitions, recap/summary, ending highlight (Ending, `self.ending`)
- overview_pacing.py: mode-breakpoint lookup + speed-weighted path building (plain functions)
- overview_animation.py: the overview's frame-by-frame animation loop (_OverviewAnimationMixin)
- overview.py: render_overview — setup + wrap-up orchestration around the above (_OverviewRenderMixin)
- course.py: the "course" overview (whole route first), branched to from render_overview (CourseOverview, `self.course`)
- cluster_zoom.py: the zoom on a cluster of stops (ClusterZoom, `self.zoom`)
- waypoints.py: render_waypoints — the per-residential-leg entry point (_WaypointRenderMixin)

`SpatialRenderer` composes all of the above, preserving the exact same
method set/behavior as the original single-file class.
"""

from functools import cached_property

from .base import _SpatialRendererBase
from .card_layout import CardLayout
from .card_stage import CardStage
from .cluster_zoom import ClusterZoom
from .course import CourseOverview
from .overview import _OverviewRenderMixin
from .overview_animation import _OverviewAnimationMixin
from .transitions import Ending
from .waypoints import _WaypointRenderMixin


# [NOTE] [Core] MRO order matters here: Python resolves same-named methods
# left-to-right, and _SpatialRendererBase (providing __init__ and shared
# state) is listed last deliberately so every mixin's own methods take
# priority over it while all mixins still see the base's attributes via
# super()/self.
class SpatialRenderer(
    _OverviewRenderMixin,
    _OverviewAnimationMixin,
    _WaypointRenderMixin,
    _SpatialRendererBase,
):
    @cached_property
    def course(self) -> CourseOverview:
        return CourseOverview(self)

    @cached_property
    def zoom(self) -> ClusterZoom:
        return ClusterZoom(self)

    @cached_property
    def ending(self) -> Ending:
        return Ending(self)

    @cached_property
    def layout(self) -> CardLayout:
        return CardLayout(self.graphics, self.pins, self.config, lambda: self._is_loop_route)

    @cached_property
    def stage(self) -> CardStage:
        return CardStage(self.layout, lambda: self.out_dir, self._get_job_config)


__all__ = ["SpatialRenderer"]
