# services/mapfetcher/maptile.py

Notes moved out of `services/mapfetcher/maptile.py`, by the name they explain (first line numbers as of the move).

## module

Tile Downloader and Map Fetcher Service (map_tile.py)
---------------------------------------------------------------------------
Handles downloading map tiles and fetching map images for route visualization.
---------------------------------------------------------------------------

## _src_python_dir

Load src-python/.env AND the frontend's repo-root .env (VITE_MAPBOX_TOKEN)
into the process environment. Explicit paths rather than dotenv's
auto-search, since the CWD this runs from (launched by the Tauri sidecar)
isn't guaranteed to be src-python. Walk up by directory NAME (not a fixed
`.parent` depth) so this survives future re-nesting — see
pydeckrecorder/common.py's identical reasoning.

## line 44: `load_dotenv(_src_python_dir.parent.parent / ".env"`

src-python/../.. == the repo root, where the frontend's own .env
(VITE_MAPBOX_TOKEN) lives — loaded second so it doesn't override an
explicit src-python/.env value already set (load_dotenv default:
override=False), only fills in what's still missing.

## _TILE_CACHE_MAX_AGE_DAYS

Tiles are cached to disk forever with no eviction otherwise — across every
project/run this grows unbounded. Best-effort age-based sweep, run once
per TileDownloader init (see _evict_stale_tiles below).

## _evict_stale_tiles

Deletes cached tile files under `cache_dir` whose mtime is older than
`max_age_days`. Best-effort and silent — a cache-cleanup failure should
never break a render, it just means the cache grows a bit more.

## _RESIDENTIAL_BOX_PAD

20% breathing room on top of the half-extent: covers the pin+label graphic (which extends past its anchor) and
the unpredictable trim the tile-grid snapping and _crop_to_aspect_ratio add on any edge.

## _residential_half_extent

(center_lat, center_lon, half_lat, half_lon) of the leg's whole path.

Centered on the path's point-density MEAN, not its bbox midpoint: a boomerang-shaped leg left the corner away
from the bend empty when centered on the bbox. Half-extent is the larger one-sided distance from that mean.

## _residential_half_extent.pin_dist_lon_scale

[NOTE] The wide shot's multiplier (2.5) suits a multi-km leg; on a short local leg it swallowed whole
neighboring hills, so those legs get the tapered LOCAL multiplier (never the tight tile: multiplier 1.0).

## _residential_half_extent.lon_scale_for_cap

[NOTE] A ramp loop or switchback can inflate the path bbox far past what the pins need; scale BOTH axes
down together (keeps the aspect) once the path diagonal exceeds RESIDENTIAL_LOOP_ZOOM_CAP x the pin diagonal.
Floored in absolute degrees so near-coincident pins don't cap the box to nothing.

## _clamp_box_to_pins

Translates the box (span, so zoom, untouched) until neither pin is within RESIDENTIAL_PIN_EDGE_MARGIN of an edge.

A zigzag leaning one way can drag the path-centered box far enough to nearly cut a pin off.

## TileDownloader.TILE_FETCH_WAIT_SECONDS

A pause between retries, so a rate limit (429) has a chance to clear: without it the zoom-decrement fallback
below fires more requests into the same limit at once.

## TileDownloader.__init__.cache_override

settings.tile_cache_dir lets a project point the cache somewhere
else (e.g. a cache shared across projects); relative paths are
resolved against directory_path so they still land inside the
project folder. Otherwise the cache every project shares (Documents/Navivi/Cache).

## TileDownloader.__init__.self.cache_dir

Always its own subfolder: the 30-day sweep below deletes every old file under cache_dir, and a
setting like "." would otherwise point it at the project's photos, audio and exports.

## TileDownloader._build_provider

[Map/Util] Picks Mapbox (higher-resolution, retina-capable tiles) when
an access token is configured, falling back to the free Esri tiles
otherwise. The token is the app's own (NAVIVI_MAPBOX_TOKEN, set by the
desktop app), then a legacy project setting, then the old env/.env names;
see services/mapbox_token.py.

## TileDownloader._build_provider.provider["r"]

@2x pulls double-density (retina) tiles — same geographic coverage
per tile, roughly 4x the pixels — for a visibly sharper map at the
same zoom level. Off by default only if explicitly disabled.

## TileDownloader._bounds2img_safe

[Map/Util] One mosaic at one zoom. On top of the per-tile retries, this file's own zoom-decrement loop (in
fetch_overview_image / fetch_residential_chunk) also backs off for a
beat before trying the next zoom specifically when the failure looks
rate-limit-shaped (HTTP 429 / "too many requests") — an unavailable
zoom level (a normal, non-rate-limit failure) still falls straight
through to the next zoom with no added delay.

## TileDownloader._fetch_stepping_down

(img, extent) at `zoom`, or the next zoom down that the provider has. A refused key (401/403) fails at
once, since every zoom would; otherwise the last error is named (key blanked) instead of a bare failure.

## TileDownloader._TILE_SIZE_PX

Mapbox answers each z/x/y address with a 512px tile (1024px with "@2x") where the zoom math below assumes
256px. Without the correction the mosaic is far bigger than the output, and the downscale crushes the labels.

## TileDownloader._MAPBOX_TILESIZE512_RESOLUTION_RATIO

Measured, not derived: meters per pixel of fetched Mapbox mosaics against the 256px formula, stable across
zoom 12/14/16 ("@2x" doubles it again). Esri tiles are plain 256px, so it must not apply to them.

## TileDownloader.(line 318: `@classmethod`)

[Map/Util] Pick a tile zoom level proportional to the physical area
being covered, continuously rather than in coarse steps: solves for
the zoom at which `output_px` pixels would span `span_meters` and
rounds UP to the nearest whole zoom. A fixed step table (the old
behavior — kept as a documented illustration of the problem, not
live code) sized correctly at the TOP of each bucket but left a span
near the BOTTOM of one stuck at the same zoom as a span nearly twice
as large: e.g. span=10001m and span=19999m both landed on zoom 14
despite a 2x difference in physical coverage, so the smaller one's
fetched tile mosaic came back well under `output_size` and had to be
upscaled (blurry, and visibly LESS zoomed-in/detailed than the
bucket's zoom number would suggest) to fill the frame. Rounding up
(never down) guarantees the fetched mosaic is always at least
`output_size` — see the `retina` note above for the other half of
getting this right (not OVER-fetching either).

## TileDownloader.fetch_overview_image.lon_scale

lon_scale corrects for the Mercator projection's east-west
compression away from the equator, so degrees of longitude are
compared to degrees of latitude on the same physical (meters)
footing rather than raw degree counts.

## TileDownloader.fetch_overview_image.(line 399: `cropped_img, new_extent = self._crop_to_box(img, e`)

Tiles come in whole-tile chunks, so the mosaic is routinely much
wider/taller than the padded bbox that was asked for - and by a
different amount per side, depending on where tile edges fall. A
padded edge landing a few metres past a tile edge pulled in a whole
extra tile (~5km) on that side, and _crop_to_aspect_ratio below
only ever trims ONE axis to the target ratio, so that extra tile
stayed in the frame (padding looked like it "extended the left only,
way too much"). Cropping to the requested window first makes the
padding mean what it says, on every side, at any value.

## TileDownloader._crop_to_box

The mosaic cut to the lon/lat `box` (w, s, e, n) it was fetched for, then to `target_ratio` around the box's
centre: the mosaic overhangs the box by up to a tile, and by a different amount on each side.

## TileDownloader._crop_to_window

Crops the tile mosaic `img` (extent `ext` = min_x, max_x, min_y,
max_y in mercator metres) down to `window` (same convention),
clamped to what the mosaic actually covers. Returns the cropped image
and its own extent, so pixel <-> map projections stay correct.

## TileDownloader._compute_residential_bbox

[Map] Shared bbox/zoom computation for a residential chunk — split out
of fetch_residential_chunk so fetch_residential_wide (the leg's wide
establishing shot) can reuse the exact same logic with a looser
bbox and no zoom floor, instead of duplicating it.

## TileDownloader._residential_zoom

Zoom for the padded (w, s, e, n) box's physical span.

Same density-calibrated formula as fetch_overview_image (see _optimal_zoom_for_span), capped by the
provider's MAX_ZOOM_LEVEL and RESIDENTIAL_MAX_ZOOM (a "looks good" ceiling: too close reads as a block crop).

## TileDownloader._residential_zoom.(line 506: `if apply_min_zoom:`)

[NOTE] Zoom floor only for short/local legs, judged on the pin distance (immune to a detour inflating
the span) so a long leg isn't dragged to street level; skipped for the wide shot, which should look zoomed out.

## TileDownloader._fetch_and_save

[Map/Util] Fetch (with zoom-decrement fallback), crop, resize, and
save — the actual network + image-IO half of a residential fetch,
shared by fetch_residential_chunk and fetch_residential_wide.

## TileDownloader.fetch_residential_wide

[Map] Wide establishing-shot variant of fetch_residential_chunk — same
chunk, a looser bbox (tuning.RESIDENTIAL_WIDE_BBOX_MULTIPLIER) and no
min-zoom floor, so it reads as "zoomed out" next to the tight tile
it's cross-faded into (see waypoints.py's leg intro sequence).

## TileDownloader._crop_to_aspect_ratio

Crops the fetched tile mosaic down to `target_ratio`.

`target_center` (mercator meters (x, y), same convention as `ext`)
is the center of the bbox the CALLER actually asked for — pass it
whenever known. Tile fetching snaps to whole-tile boundaries, so
the mosaic `img`/`ext` routinely covers noticeably more than the
requested bbox, and NOT symmetrically: which side gets the extra
margin depends on where tile edges happen to fall, unrelated to
where the caller's bbox actually sat. Center-cropping on the
mosaic's OWN midpoint (the old behavior, still used as a fallback
when `target_center` is omitted) inherits that asymmetry — it can
trim INTO the caller's intended bbox on one side while leaving
pointless extra margin on the other, which is exactly how a route
with enough requested padding on paper still ended up clipped off
the top of frame: the real crop window had silently drifted south
of where the padding calculation assumed it would be centered.
Centering on the caller's own target instead keeps the crop
anchored to what was actually asked for, clamped so it never
reads outside the fetched mosaic's own bounds.

## TileDownloader._crop_to_aspect_ratio.(line 636: `return img[y0 : y0 + target_h, :], (`)

Image row 0 is the NORTH edge (max_y) and row (h-1) is the
SOUTH edge (min_y) — row index increases as Y decreases. So
the new top row (y0) is the new max_y, and the new bottom row
(y0 + target_h) is the new min_y. Returning them swapped (as
this did before) inverts the y-extent for every mode/tolerance
of vertical crop, corrupting every lat/lon -> pixel projection
against this image.

## TileDownloader.extents_only
A walk planned without a recording draws on the 3D map, so it skips the flat pictures (the slowest step on a new project)
and only works out where they would lie.
