# Notes: .agents/pymap/services/vdoprocessing/spatial_renderer/__init__.md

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
