# services/vdoprocessing/videopipeline/render_checkpoint.py

Notes moved out of `services/vdoprocessing/videopipeline/render_checkpoint.py`, by the name they explain (first line numbers as of the move).

## module

Step 4's render manifest: the hash of everything the route render is made from, per input, so a rerun
only renders again when the route itself changed.

## _render_checkpoint_key

Fingerprint of every input that can change what render_route_video
produces. The checkpoint below used to trust bare output-file
existence alone: render once, then edit waypoints/settings/popups in
job_config.json and render again, and it silently handed back the
STALE video with nothing to say it hadn't actually re-rendered. This
hash is stored alongside the manifest and compared on the next run so
"the output files still exist" and "nothing that affects them has
changed" are no longer treated as the same thing.

Hashes job_config.json's raw bytes (the file the app writes every
edit to — waypoints, settings, popups, colors, all of it) plus the
route track and narration timing, since those two aren't part of
job_config.json but still change what gets rendered (a different GPS
source or re-recorded narration shifts the animation even if the
config file itself is untouched).

route_df's own "timestamp" column is normalized to seconds elapsed
since the route's first point before hashing, rather than hashed as
the absolute wall-clock values it comes in as. The map editor
regenerates raw_track.gpx with fresh `<time>` tags anchored to
whatever moment the project was last SAVED (see fileSystem.ts's
saveProjectData, not the route itself), on every save whether the
route actually changed or not — so the absolute timestamps drift on
every save even for byte-identical waypoints/geometry. Hashing them
as-is invalidated this checkpoint on every single render regardless
of whether anything a viewer would notice had changed. The RELATIVE
spacing between points (how long each leg took) is what actually
affects the render and is unaffected by when the file was saved, so
that's what gets hashed instead.

## _render_checkpoint_key.(line 73: `hasher.update(route_df[["latitude", "longitude"]].`)

Geometry only: the GPX times are re-stamped on every save and the CSV
keeps whole seconds, so times/durations shift by seconds run to run.

## _checkpoint_parts.(line 139: `from services.vdoprocessing.spatial_renderer.overv`)

A new overview look (its render version) re-renders the overview; a manifest from before this has none,
so each project re-renders its overview once.

## _checkpoint_parts.(line 144: `from services.vdoprocessing.route2vdo import LEG_R`)

Likewise a new leg look (LEG_RENDER_VERSION): without it here, the whole render was skipped before any
leg compared its own fingerprint, so a version bump never reached a project that had rendered before.

## ROUTE_CHECKPOINT_PARTS

The route render is reused unless the waypoints' route inputs changed (or
an output is missing). Not route.geometry: the app can save a different
GPX line for the same waypoints (see route_inputs.py).
route.photos: a new or upscaled pop-up photo has to reach the overview and legs.
route.markers: a new pin picture too (absent, so unchanged, for a project with none).
route.map_style: the video's map style or tile sharpness (absent, so unchanged, until a project sets one).
route.overview_voice: the overview's cue times and voice length (set by render_route_video).
route.map_language: the label/on-screen text language (absent for a config that never had one).
route.hud: hud.json, a style or theme file, or the themed look's version (absent for a project that is not themed).
route.speeds: the ferry's reported speed (absent for a route without a ferry).

## _route_changes

The route inputs that differ from the manifest's record (empty when the route is unchanged).

Only the route itself (or a missing output) invalidates the render; other input changes are logged and ignored.

## reuse_render_manifest

(the manifest's paths when the route is unchanged and every output exists, else None; whether the
overview must be rendered again because the route changed).

## reuse_render_manifest.overview_stale

The overview also skips itself when its file exists; its script,
cues and stops may be what changed, so it must be rendered again.
The old file is NOT deleted: the new render is written aside and
only replaces it once it is complete, so an interrupted run
never leaves the project without an overview.
Only the legs' version or voices: the overview is still what it was.
