# services/vdoprocessing/spatial_renderer/base.py

Notes moved out of `services/vdoprocessing/spatial_renderer/base.py`, by the name they explain (first line numbers as of the move).

## module

Shared setup for SpatialRenderer: __init__, mode-speed config, small job-config
and heading helpers used across the overview/waypoint renderers.

## _SpatialRendererBase._DEFAULT_MODE_SPEED_KMH

[NOTE] [Config] Fallback real-world average speed (km/h) per travel mode — overridable
per-project via job_config.json's settings.mode_speeds_kmh, e.g.
{"walking": 3, "car": 70, "ferry": 36}. This is the REPORTED speed —
what a leg's summary-card "time" is estimated from when real GPS
timestamps are missing — not what drives the on-screen animation
pace (see _DEFAULT_ANIMATION_SPEED_KMH below). Values live in
services/tuning.py, the shared home for every hand-tunable constant
across spatial_renderer + graphicengine.

## _SpatialRendererBase._DEFAULT_ANIMATION_SPEED_KMH

[NOTE] [Animation] Single speed that drives the on-screen ANIMATION pace
(_mode_speed_factor) for EVERY travel mode by default, kept
deliberately separate from the reported (real-world) speeds above.
Animating each mode at its own real-world speed made a 70+ km/h
car/ferry leg zip by relative to a walking one purely because of
their real-world speed gap — so every mode now shares one display
pace instead, and only the REPORTED numbers still vary per mode for
actual distance/time calculations. Overridable per-mode via
settings.animation_speeds_kmh for a project that wants one mode to
stand out again.

## _SpatialRendererBase._REFERENCE_KMH

Fixed anchor "1x" pace that every mode's factor (including walking's
own) is computed against — NOT whatever "walking" happens to be
configured as. Self-normalizing against walking would make walking's
own configured speed a no-op (any value divided by itself is always
1.0), which defeats the point of it being a tunable setting.

## _SpatialRendererBase._MIN_SPEED_FACTOR

Clamp bounds for every derived on-screen speed factor below — see the
"Clamped so no leg is compressed..." comment in __init__ for why.

## _SpatialRendererBase._MIN_HEADING_SAMPLE_DIST_PX

Minimum on-screen pixel movement between two heading samples for the
direction to be trusted rather than treated as rounding noise — shared
by _initial_heading and _smoothed_heading below.

## _SpatialRendererBase._clamp_speed_factor

Clamped so no leg is compressed to a barely-visible handful of frames or made
slower than a near-standstill.

## _SpatialRendererBase._animation_speed_factors

On-screen pace factor per mode. Every mode shares one display pace
(_DEFAULT_ANIMATION_SPEED_KMH) so a real-world-fast car/ferry leg doesn't zip by
relative to a walking one; settings.animation_speeds_kmh opts a mode out.

## _SpatialRendererBase._animation_speed_factors.walking_default_kmh

[NOTE] [Animation] Walking and ferry don't share the flat baseline: ferry's default
derives from walking's already-slowed pace so it stays visibly faster than walking.

## _SpatialRendererBase.__init__.self.mode_speed_kmh

[NOTE] [Config] Kept (not just the derived factor) so a leg missing real timestamps
can still estimate a travel time from distance/speed for its summary card.

## _SpatialRendererBase.__init__.self._default_mode_speed_factor

Fallback for a mode with no entry above: the same uniform default pace, not a
hardcoded 1.0 that would give it yet another speed.

## _SpatialRendererBase.__init__.(line 121: `**tuning.TRIGGER_RADIUS_PADDING_DEFAULTS,`)

[NOTE] [Animation] "overview" was generous enough (marker_radius + 25px) that a
waypoint's pin/popup could fire while the traveler was still
visibly short of it — tightened so arrival reads as actually
reaching the pin, not just passing near it. Both remain
overridable per-project via job_config.json's settings.

## _SpatialRendererBase.__init__.self.transition_cfg

[NOTE] [Animation] How long the popup card takes to confirm its position (a brief
static hold on the small card) before it starts growing, then how
long the grow-to-fullscreen itself takes — slow and deliberate
(2-3s) rather than a snap cut, so the viewer can actually track
the photo scaling up rather than it just appearing full-frame,
then a progressive blur once fullscreen, then cut — reads as a
deliberate close instead of an abrupt jump into whatever plays
next. Defaults in services/tuning.py, overridable per-project via
job_config.json's settings.fullscreen_transition.

## _SpatialRendererBase.__init__.self.enable_fullscreen_popups

Global kill switch for the "scale up to fill the screen" popup
style — when off, every waypoint (regardless of its own
image_display setting) uses the small pip card instead.

## _SpatialRendererBase.__init__.self.hide_route_on_popup

When True, the route line is hidden (only pins/points stay visible)
for the duration a popup card is frozen on screen.

## _SpatialRendererBase.__init__.self.hide_upcoming_pins_on_popup

When True, only already-arrived waypoint pins are drawn during the
arrival pause/popup — with many stops on screen, every not-yet-
reached pin competing for attention makes it hard to tell which
one just triggered.

## _SpatialRendererBase.__init__.self.last_ending_hard_ended

Set by render_overview() after each run — True when the video
already ended on its own blur-out (see _render_ending_highlight),
so callers (route2vdo.py) know not to bolt an extra frozen hold
onto a clip that was deliberately built to end right there.

## _SpatialRendererBase._is_loop_route

True when this project's start_point and end_point are (near-)
identical real-world coordinates — an out-and-back or round trip
that returns to exactly where it began, rather than two distinct
places that just happen to be close. Cached on the instance since
_get_job_config re-reads job_config.json from disk every call and
this is checked on every pin draw.

## _SpatialRendererBase._initial_heading.(line 195: `"""Bearing to start _smoothed_heading's blend from`)

[NOTE] [Animation] Uses the path's own geometry rather than a fixed
default so the initial heading is already correct before
_smoothed_heading has any history to blend from.

## _SpatialRendererBase._initial_heading

Bearing to start _smoothed_heading's blend from, computed from
the path itself (first point to the first later point far enough
away for a stable direction, falling back to point 0 -> the last
point for a very short path) — rather than a hardcoded 0.0 (due
east), which made the transport icon visibly point the wrong way
for the first several frames of a leg, until _smoothed_heading's
own blend caught up with the real direction of travel.

## _SpatialRendererBase._smoothed_heading

Blends the new frame-to-frame heading into the previous smoothed
heading, and ignores movement smaller than `min_dist` outright.

The animated path is now straight-line interpolation between the
real (simplified) route points, so through a winding, non-straight
stretch the true heading changes abruptly at every vertex — and
`path_history` stores rounded integer pixel coordinates, so on a
short step the raw atan2 direction is dominated by rounding noise
rather than the actual travel direction. Both together make the
travel icon visibly shake as it moves. Blending (circularly, via
the sin/cos components — angles can't be linearly averaged across
the 359°/0° wrap) trades a little turning responsiveness for a
stable-looking heading.

`alpha` scales up toward 1.0 as the raw-vs-previous angle gap
widens, rather than staying fixed — a fixed low alpha smooths out
rounding jitter fine on a gentle GPS track, but a hand-drawn
"draw"-mode route can pack several sharp real switchbacks into
just a few frames each; blending all of them at the same slow
rate meant the icon was still easing toward one corner's true
heading when the next corner already arrived, so it never
actually lined up with the line it was following ("confused").
A genuinely large angle change is a real vertex, not noise, and
is now believed almost immediately; small changes still smooth
at the original slow rate.

That boost is itself scaled down for a short step (`dist` close
to `min_dist`): a step's raw_angle comes from rounded integer
pixel coordinates, and for a SHORT step a ±1px rounding wobble
can swing atan2's result by a large angle despite barely any real
movement — trusting that as "a real sharp corner" and snapping
toward it produced the opposite problem: the icon occasionally
flipping to face the wrong way for a frame or two on an
unremarkable stretch. Only a long-enough (confidently measured)
step now gets the full fast-turn response; a short one still
blends at the original slow, stable rate regardless of how large
its (unreliable) angle_diff looks.

## _SpatialRendererBase._smoothed_heading.turn_confidence

Below ~4px a step's direction is noisy; at/above it, trust the
angle fully.

## _SpatialRendererBase._get_job_config.(line 295: `if not data.get("directory_path"):`)

Unlike JobConfigManager (job_config.py:119-121), this is a
raw json.load with no directory_path normalization — a
config file on disk that never had directory_path written
into it left callers like MapFetcher.fetch_image falling
back to a bare "assets" relative path, which resolves
against the SIDECAR PROCESS's cwd (src-tauri) instead of
the project folder, writing map images into
src-tauri/assets/assets/image/map/ rather than the
project's own directory. search_dir is exactly the folder
this job_config.json was actually found in, so anchor it
here the same way JobConfigManager would.
