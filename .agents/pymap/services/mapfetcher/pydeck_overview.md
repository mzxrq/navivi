# services/mapfetcher/pydeck_overview.py

Notes moved out of `services/mapfetcher/pydeck_overview.py`, by the name they explain (first line numbers as of the move).

## module

Pydeck-rendered static overview background — an alternative to
TileDownloader.fetch_overview_image's raster tile stitching,
using deck.gl's own Mapbox basemap instead.

Locked to a top-down camera (pitch=0, bearing=0) so the projection stays a
simple, non-perspective Web Mercator map — the same closed-form math
RouteGeometryProcessor.project_latlon_to_pixel already uses for every
downstream pin/popup/leader-line placement keeps working completely
unmodified. A tilted/rotated camera (as pydeckrecorder's own
residential/driving mode uses, see recorder.py's pitch=60/bearing=30) would
turn this into a full 3D perspective that simple extent-based pixel math
can't reproduce — that tradeoff is the reason this stays a SEPARATE, single
static-image capture rather than reusing recorder.py's per-frame animation
path.

Because the deck.gl camera fits the target bbox via a continuous
(fractional) zoom instead of the raster path's fixed integer tile-zoom levels,
the returned image needs no post-crop at all — it's screenshotted directly
at `output_size` already framing the exact requested bbox.

## _fit_bbox_to_aspect

Identical expansion to TileDownloader.fetch_overview_image (maptile.py)
— grows whichever axis (lon or lat span) is too narrow for the target
aspect ratio, centered on the existing bbox. Kept in lockstep with that
version so the two background sources frame a route the same way.

## compute_pydeck_view

Returns (center_lon, center_lat, zoom, extent) for a top-down
deck.gl camera that frames `bounding_box` (aspect-corrected to
`output_size`) exactly. `extent` is in the same
(min_x, max_x, min_y, max_y) Web Mercator meters convention
RouteGeometryProcessor.project_latlon_to_pixel expects — derived
directly from the SAME aspect-corrected bbox the camera is framing
(not independently re-derived from the zoom), so the two can't drift
apart from each other.

## compute_pydeck_view.center_lat

Web Mercator's Y axis is nonlinear in latitude — averaging s/n
directly (the geographic midpoint) drifts from the true vertical
CENTER of the projected extent as latitude grows. Inverting the
mercator-meters midpoint instead keeps the deck.gl camera's actual
rendered center exactly aligned with `extent`'s own midpoint.

## fetch_overview_image_pydeck

Pydeck/deck.gl equivalent of TileDownloader.fetch_overview_image —
same (path, extent, size) return shape, so callers (see
MapFetcher.fetch_image) can switch between the two sources without
touching anything downstream. Renders one top-down deck.gl Mapbox
basemap frame and screenshots it directly at `output_size`.

## fetch_overview_image_pydeck.deck

No layers — this is purely the basemap plate that pins/popups/route
line get drawn onto afterward by the existing OpenCV overlay code,
same role TileDownloader.fetch_overview_image's PNG plays today.

## _center_for_fixed_screen_point

The (longitude, latitude) the camera must center on, at `zoom`, so
that (target_lon, target_lat) lands exactly at pixel
(target_px, target_py) — the pan half of "zoom toward this point
while keeping it fixed on screen", worked out algebraically from the
same linear extent<->pixel relationship
RouteGeometryProcessor.project_latlon_to_pixel uses (valid because the
camera is locked top-down/pitch=0 — see this module's docstring).

## _capture_zoom_frames

Reuses a SINGLE page load across every requested (lon, lat, zoom)
view state — driving deck.gl's camera live via `setProps` (same API
pydeckrecorder's own per-frame driving-mode camera uses, see
renderer.py) and screenshotting after each real repaint
(_wait_for_paint), rather than reloading a fresh page per frame. A
reload-per-frame approach would pay the ~2.5s tile-settle wait
_capture_static_deck uses on every single frame — for a real
multi-second zoom sequence that's the difference between a few
seconds total and minutes.

## _capture_zoom_frames.(line 194: `async with open_page(html_path, html_dir, output_s`)

Without this, Playwright defaults to 1x — a plain,
non-retina capture — noticeably softer than what an
actual interactive map shows on any real (typically
2x+) display, and softer than the "retina=True"
tiles the rest of this app already fetches for the
static overview background (see MapTile's own log
line). Screenshots come back at 2x output_size;
capture_pydeck_zoom_sequence downsamples each one
back to output_size, which is what actually buys the
extra sharpness (supersampling), not just a bigger
image.

## _capture_zoom_frames.(line 222: `await page.wait_for_timeout(350)`)

A repaint (_wait_for_paint) only guarantees the
CANVAS drew a frame — it does NOT mean the new
zoom's vector tiles have finished arriving or that
Mapbox's label placement (asynchronous, separate
from the raster draw) has settled. Without this,
every frame except the very first (which gets a
long initial wait in _capture_static_deck/above)
rendered street/building geometry with NO text
labels at all — verified empirically: a captured
frame at zoom ~15.5 with only _wait_for_paint had
zero road names, even though that zoom level
normally shows them once tiles finish loading.

## capture_pydeck_zoom_sequence

A GENUINE dynamic zoom — `num_frames` real deck.gl re-renders as
the camera pushes in from the base overview view toward
(target_lat, target_lon), panned each frame so that point stays fixed
at the exact pixel it sits at in the base (zoomed-out) frame — rather
than fetch_overview_image_pydeck's single static screenshot digitally
cropped/upscaled afterward (the Ken Burns approach used elsewhere in
this codebase, see transitions.py's _ken_burns_hold). The tradeoff for
the extra render cost (num_frames real captures instead of one) is
that the map itself gets visibly sharper/more detailed as it zooms in
— actual higher-resolution tiles, not upscaled pixels.

Returns a list of (frame_bgr, extent) pairs, one per frame — extent
changes with zoom, so the caller re-projects (via
RouteGeometryProcessor.project_latlon_to_pixel) whatever pins/props
need to be drawn on each frame fresh, rather than reusing one fixed
pixel position throughout — that per-frame re-projection is what
keeps a prop's position correct as the deck.gl camera's own actual
view genuinely changes underneath it, as opposed to Ken Burns, where
the same guarantee comes for free from cropping one already-composited
image. The base (frame 0, most-zoomed-out) view exactly matches
fetch_overview_image_pydeck's own output for the same bounding_box/
output_size, so a sequence started here picks up seamlessly from an
already-displayed static pydeck overview background.

Pass `route_latlon` (the route as (lat, lon) pairs) to have the view
the push ENDS on chosen by choose_route_focus_view rather than assumed:
it settles on the tightest framing that still shows the route running
through the target point, instead of zooming a fixed `zoom_boost` with
the point pinned to whatever screen pixel it happened to occupy in the
wide shot. That pinning is what left the close-up looking like a map of
nothing in particular whenever the point sat near a frame edge — the
line simply ran out of the shot as the camera pushed in. Without the
argument the original fixed-boost, fixed-pixel behaviour is unchanged.
`end_view` (lon, lat, zoom) instead makes the push end on exactly that view.

## capture_pydeck_zoom_sequence.end_view

Bounded by the zoom this would have used anyway: the chooser may
pull BACK from it to keep the line in shot, never past the wide
shot the push starts from.

## _zoom_push_view_states.px

[NOTE] Interpolating the CENTER in lon/lat flies the target off-screen early in the push (the
frame shrinks exponentially with zoom, the center closes linearly). Interpolate the target's own
SCREEN PIXEL (base to end, both on-screen) and solve for the center instead: a straight line
between two in-bounds points never leaves the rectangle.

## _capture_zoom_raw

Renders one deck.gl screenshot (PNG bytes) per view state. `sink` (anything with `.append`) takes each
one as it is shot instead of a list holding them all (a long run of 2x captures runs to gigabytes).

## _decode_zoom_frames

Decodes the captures and shrinks them back to output_size.

[NOTE] _capture_zoom_frames captures at 2x (device_scale_factor); INTER_AREA downsampling turns that into
crisper text/edges, and every downstream consumer assumes exactly output_size pixels.

## _capture_zoom_frames

The ending and the overview's end zoom take 75 pictures of a 3840 x 2160 page. Chromium draws in software (the graphics
chip stays off, a PC crashed on it), so each one counts: PNG took 2.0 s of the 2.7 s, JPEG 95 takes 0.9 s and differs by
0.6 of 255 before the picture is halved. `_LOADED_JS` waits only while the map is not finished; label fading is off, so a
picture never catches half a label (with the fixed 350 ms wait the 300 ms fade was always over too).

## _capture_shared

Two browsers side by side took 26 s for 48 pictures instead of 33 (one ordinary browser: 38). The first half goes straight to
`out_frames`, which may write to disk; only the second half is held in memory.
