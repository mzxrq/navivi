"""Spatial Renderer Service — proximity-based triggering for the legacy
overview and waypoint maps, split by concern:

- base.py: __init__, mode-speed config, job-config/heading helpers (_SpatialRendererBase)
- pins.py: waypoint pin coloring and drawing (PinPainter, held as self.pins)
- card_layout.py: where the photo cards go (CardLayout, `self.layout`), with pill_lattice.py / pill_slots.py
  (`layout.pills`, `layout.slots`), layout_geometry.py and layout_spaces.py
- card_stage.py: baked pop-ups over time and the recap frame (CardStage, `self.stage`)
- transitions.py: cut/fade + blur-out transitions, recap/summary, ending highlight (Ending, `self.ending`)
- overview_pacing.py: mode-breakpoint lookup + speed-weighted path building (plain functions)
- overview_animation.py: the overview's frame-by-frame animation loop (WalkAnimation, `self.walk_animation`)
- overview.py: render_overview — setup + wrap-up orchestration around the above (WalkOverview, `self.walk`)
- course.py: the "course" overview (whole route first), branched to from render_overview (CourseOverview, `self.course`)
- cluster_zoom.py: the zoom on a cluster of stops (ClusterZoom, `self.zoom`)
- waypoints.py: render_waypoints — the per-residential-leg entry point (LegMapRenderer, `self.legs`)

Larger parts keep their pieces beside them: overview.py with overview_plan.py / overview_checkpoint.py /
overview_intro.py; course.py with course_timing.py / course_marks.py; overview_animation.py with walk_state.py /
walk_stops.py; waypoints.py with leg_parts.py / leg_intro.py; card_layout.py with ring_layout.py.

`SpatialRenderer` holds one of each; none of them is a mixin.
"""

from functools import cached_property

from .base import _SpatialRendererBase
from .card_layout import CardLayout
from .card_stage import CardStage
from .cluster_zoom import ClusterZoom
from .course import CourseOverview
from .overview import WalkOverview
from .overview_animation import WalkAnimation
from .transitions import Ending
from .waypoints import LegMapRenderer


# The renderer holds the state of a render (base.py) and one object per concern; each is built on first use.
class SpatialRenderer(_SpatialRendererBase):
    @cached_property
    def walk(self) -> WalkOverview:
        return WalkOverview(self)

    @cached_property
    def walk_animation(self) -> WalkAnimation:
        return WalkAnimation(self)

    @cached_property
    def legs(self) -> LegMapRenderer:
        return LegMapRenderer(self)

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
