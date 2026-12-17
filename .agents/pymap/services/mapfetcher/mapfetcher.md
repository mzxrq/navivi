# services/mapfetcher/mapfetcher.py

Notes moved out of `services/mapfetcher/mapfetcher.py`, by the name they explain (first line numbers as of the move).

## module

MapFetcher Service (mapfetcher.py)
---------------------------------------------------------------------------
Orchestrates geographic data parsing and image downloading.
Imports core geometry and tile downloading from map_engine.py.
---------------------------------------------------------------------------

## _boundary_positions

Which sorted-waypoint POSITIONS act as leg boundaries.

With merge_stopbys on, a stop-by strictly between two boundaries merges into the leg
spanning them instead of starting its own; the trip's first/last waypoint is always a
boundary. A waypoint skipped in video export is never one either: the walker passes it
(a pip card, see pedestrian.py's pip_only path).

## _unwrap_popup_image

job_config stores popup_image as a LIST (the UI's multi-image field); the image loader
downstream only matches a plain path string.

## _stopby_marker.(line 85: `"lat": wp.get("lat"),`)

[NOTE] [Map] The waypoint's own coordinate, so a stop-by only observed from the trail
(island, viewpoint across water) is drawn where it is, not at the nearest track row.

## _stopby_marker.(line 90: `"connect_to_route": visits_stopby(wp) or bool(wp.g`)

The walk pauses here (stopby_visits: connected, or any stop-by with a photo in the
"course" overview type). A Closed place is never walked to, but the leg stops on its
fullscreen photo too.

## _stopby_marker.(line 94: `"waypoint_id": wp.get("id"),`)

The waypoint's stable job_config id: route2vdo resolves its RAW position in
job_config's "waypoints" (not a position in this padded copy).

## _build_segments

(start_row, end_row, arrival_wp, departure_wp, merged stop-by markers) per leg.

Each segment carries its own waypoint dicts, since merging boundaries breaks positional
indexing into `waypoints`.

## _plan_leg_jobs.(line 166: `leg_lat1, leg_lon1 = route_df.iloc[seg_start][["la`)

[NOTE] [Map] Straight-line distance between the leg's own pins gates the wide establishing
shot (tuning.RESIDENTIAL_WIDE_MIN_DISTANCE_M). Deliberately NOT the path distance: a short
leg can wind a long way, but with close pins the wide and tight tiles land at nearly the
same zoom anyway.

## _fetch_all_tiles

Fetch every chunk's map tile through a small thread pool.

[NOTE] [Map] Pure network wait (the GIL is released), so fetches overlap; TileDownloader keeps
no per-call mutable state, so sharing it is safe. The worker count (tuning.py) stays modest to
clear the provider's rate limiting; its wait/retry backoff still applies per call.

## _mid_markers

Merged-in stop-bys in this chunk, drawn as a pin as the traveler passes (waypoints.py's
mid_marker_pins), separate from the leg-arrival popup. connect_to_route and popup_image must
both be carried through, or a connected stop-by's fullscreen photo pause never triggers.

## _assemble_chunk.(line 335: `"start_waypoint_id": job["start_wp"].get("id"),`)

[NOTE] [Map] Endpoint ids from the leg's own waypoint dicts: labels can repeat in one
project (a route through the same city twice), ids are unambiguous.

## MapFetcher.fetch_image

The overview's background map: the deck.gl page seen straight down (GPU), or an error that says why not.
`raster` (stitched tiles, CPU) is only for a picture that is not the video: a preview.

## MapFetcher.process_residential_sequence

Core orchestrator logic utilizing the dedicated Downloader and Geometry classes.

`leg_index`: when given, only that ONE leg (0-indexed, in travel
order, AFTER stop-by merging is applied) is planned/fetched at all
-- every other leg's map tile fetch is skipped entirely, not just
excluded from the returned sequence. Applied right after `segments`
is built below (the point stop-by merging has already resolved),
so the leg numbering here always matches the final, merged leg
count a caller would see in the full (unfiltered) result.

`merge_stopbys` (default from tuning.DEFAULT_MERGE_STOPBY_WAYPOINTS):
when True, a stop-by waypoint ("isStopBy": true) does NOT get its own
leg/tile boundary — it merges into whichever real-to-real leg it
falls inside, surfacing only as a "mid_markers" entry on that leg's
first chunk's sequence_data (a pin drawn as the traveler passes, no
popup/summary-card). When False, every stop-by is a full leg
boundary exactly like a real waypoint (the old behavior).

## MapFetcher.process_residential_sequence.jobs

Pass 1: plan every chunk across every leg (CPU-only) so pass 2 can fetch them all
through a thread pool instead of one leg at a time.

## MapFetcher.process_residential_sequence.(line 479: `for job_index, job in enumerate(jobs):`)

Pass 3: assemble in the ORIGINAL leg/chunk order (the pool finishes in any order, but
video assembly needs route order).
