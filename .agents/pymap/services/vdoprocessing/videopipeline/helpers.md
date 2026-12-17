# services/vdoprocessing/videopipeline/helpers.py

Notes moved out of `services/vdoprocessing/videopipeline/helpers.py`, by the name they explain (first line numbers as of the move).

## logger

Standardized logger — writes to logs/app.log AND stderr, matching
every other service module in this codebase.

## PIPELINE_LABELS

Re-exported so existing `from .helpers import PIPELINE_LABELS` call sites
don't need to know it actually lives in tuning.py — it's defined there
(not here) because spatial_renderer/overview.py also needs it and can't
import this videopipeline package without a circular import
(videopipeline/__init__.py eagerly imports render_step.py, which imports
spatial_renderer).

## safe_label

The one canonical filename-safe label sanitizer, shared by every
domain (TTS, attraction, subtitles) — strips to alnum/space/underscore/
hyphen, then replaces spaces with underscores. Previously reimplemented
independently as services/cli/helpers.py's _video_safe_label,
audio_step.py's _safe_audio_label, and (looser, punctuation-preserving)
inline in attraction_step.py — those three could disagree on the same
label, silently desyncing filenames across domains.

## attraction_output_filename

Canonical attraction-video filename for waypoint `idx` (0-based).
timeline_step.py's _ATTRACTION_RE depends on this exact format.

## attraction_audio_filename

Canonical TTS audio filename for waypoint `idx`'s ATTRACTION-only
narration (0-based) — deliberately its own "04_attraction_" namespace,
distinct from waypoint_audio_filename's "02_waypoint_" arrival+
attraction COMBINED audio. The attraction clip must only ever play its
own attractionNarration text (or nothing, when that field is blank),
never the arrival narration that combined audio also carries.

## project_audio_dir

Every generated output (audio, video, subtitles) lives grouped under the
project's assets/ folder, alongside the raw input assets (popup images)
that already live there — e.g. <project>/assets/audio, not
<project>/audio. Centralized here so every step/CLI command agrees on the
same layout instead of each independently joining "audio"/"video"/
"subtitles" onto a project directory.

## project_route_video_dir

Route outputs (overview map, residential leg clips, the render manifest)
and attraction outputs (ComfyUI/Wan2.2 image-to-video clips) used to share
one flat assets/video/ folder, which made it hard to tell the two domains'
files apart at a glance. Split into their own subfolders; intro/outro and
the final subtitled/concatenated videos still live directly under
project_video_dir since they aren't specific to either domain.

## _find_leg_cache_key

Finds the .routecache.json entry for the leg from_wp -> to_wp, by
nearest-coordinate match on the key's own start/end points (tolerant of
the key's 5-decimal rounding). Shared by the mode and geometry lookups
below so both agree on exactly the same cache entry for a given leg.

A key is "lat,lng|lat,lng|mode|customHash" — FOUR fields, the last one
a hand-drawn leg's own geometry hash (empty for every other mode). See
the frontend's own key builders (src/services/fileSystem.ts and
src/features/map/hooks/useMapRouting.tsx), which have always written
that trailing field. Unpacking exactly three fields here (as this did)
raised ValueError on EVERY key and skipped it, so the whole route
cache silently resolved to nothing: no leg ever got its cached mode,
and _resolve_leg_geometry_from_cache never returned a routed polyline
either, leaving hand-drawn legs to fall back to the raw GPS track.

## _resolve_leg_mode_from_cache

Returns the leg's mode ("walking"/"ferry"/...) from its
.routecache.json entry — the mode a project that no longer records
`routeMode` on its waypoints falls back to (see _build_point_modes,
where an explicit routeMode wins).

The mode is the key's THIRD field, not its last: a key ends with a
hand-drawn leg's geometry hash ("...|draw|[[34.27,135.06],...]"), so
reading the last field (as this did) returned that hash — or, for
every other mode, the empty string it ends with.

## _resolve_leg_geometry_from_cache

Returns the leg's actual routed polyline (a list of [lat, lon] pairs,
ordered from_wp -> to_wp) from its .routecache.json entry, or None if no
matching entry exists. This is the same path the map UI itself draws
(see src/utils/mapUtils.ts's routeCache), as opposed to route_df's own
GPS track, which for some travel modes (e.g. a ferry crossing) may not
reflect the real route at all.

## _build_point_colors

Per-point BGR leg colour (None = use the mode colour), aligned with
_build_point_modes: point i belongs to the leg departing waypoint
leg_idx - 1, and the last leg's colour carries to the end.

## _build_point_modes

Assigns a travel mode ("walking"/"ferry"/"airplane"/...) to every
route point. Each leg's mode comes from the DEPARTING waypoint's own
`routeMode` field, falling back to that leg's `routing_cache` entry
(.routecache.json, keyed "lat,lon|lat,lon|mode|customHash" by the
departing waypoint — matches the frontend's own routing/cache-pruning
convention) for projects that don't record routeMode. The mode carries
forward past the last waypoint for the final leg to the destination.

routeMode wins because it is the field a project is actually edited
through: the cache records what a leg was last ROUTED with, so a leg
whose mode was changed without re-routing (a ferry crossing the
router has no water route for, say) would otherwise keep reporting
the stale mode its geometry happened to be computed with.

## _build_point_modes.mode_aliases

"direct" (a straight-line routing choice) and "draw" (a hand-drawn
custom-route leg) both render/report as walking rather than getting
their own distinct identity — see tuning.MODE_ALIASES.
