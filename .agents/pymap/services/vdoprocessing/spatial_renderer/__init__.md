# services/vdoprocessing/spatial_renderer/__init__.py

Notes moved out of `services/vdoprocessing/spatial_renderer/__init__.py`, by the name they explain (first line numbers as of the move).

## module

Spatial Renderer Service — proximity-based triggering for the legacy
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
