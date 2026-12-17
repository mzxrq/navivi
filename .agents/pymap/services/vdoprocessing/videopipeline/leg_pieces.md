# services/vdoprocessing/videopipeline/leg_pieces.py

Notes moved out of `services/vdoprocessing/videopipeline/leg_pieces.py`, by the name they explain (first line numbers as of the move).

## module

Resolves each residential leg piece's own narration/subtitle.

Every leg's narration is DESTINATION-based: each piece (a whole simple
leg's only piece, or one piece of a leg a connectToRoute stop-by's
fullscreen photo-pause cut into several -- see pydeckrecorder/pedestrian.
py's `landmarks` docstring and route2vdo.py's own note on the "_contN"
filename convention) is the walk TOWARD its own next stop -- a landmark, or
the leg's actual destination for its last (or only) piece -- and plays
THAT stop's own narration, never the departure waypoint's. This is what
stops a waypoint's own narration from playing twice: once approaching it
(as some earlier leg/piece's target) and again leaving it (which is what a
departure-based model would otherwise do for the very next leg).

If a piece's target narration runs longer than the piece's own natural
video length, the piece's video is padded with a held last frame
(mirroring img2vdo.py's own narration-hold trick for attraction clips) so
its fullscreen photo-pause (or, for a leg's last piece, the walk itself)
visibly holds until the narration finishes, instead of cutting away
mid-sentence.

Before this existed, a leg was departure-based: every piece of a cut leg
got the SAME departure waypoint's narration/subtitle muxed on unmodified,
so it audibly restarted from the beginning (and the same subtitle cues
re-appeared from the start) on every piece — and a connected stop-by's own
written narration never played anywhere at all.

Computed ONCE, right after Step 4 (render_route_video) produces the silent
per-leg video files, and reused by both Step 5 (subtitle_step.burn_subtitles,
which needs the right subtitle to burn onto each piece's pixels) and Step 6
(timeline_step.legs_clips, which needs the right audio to mux at final
export) — burning happens before the timeline is built, so a split computed
only at Step 6 would be too late to affect what's actually burned onto the
video. Also returns an updated `video_paths` list (pieces needing a pad are
swapped for their padded copy) for pipeline.py to use from Step 5 onward.

## _RESIDENTIAL_LEG_RE

Matches waypoints.py's chunk_filename / route2vdo.py's "_contN" convention —
every piece of a cut leg shares this same prefix.

## _MIN_PAD_SECONDS

Below this, a video/audio length mismatch isn't worth padding a whole
extra encode for.

## END_BUFFER_SECONDS

A clip runs this long past the end of its narration, so the voice finishes
on screen instead of the clip cutting away on its last word.

## _pad_video_tail

Extends `video_path` by `pad_seconds`, holding its last frame (same
tpad clone technique as vdoexporter.VideoExporter.finalize_clip's own
hold_to path). Returns the new padded file's path, or None on failure
(caller keeps the original, unpadded file in that case).

## _pad_video_tail.(line 70: `if padded.exists() and padded.stat().st_mtime >= s`)

Kept from an earlier run when made from this same piece for this length: a longer one (the narration got
shorter since) would end on seconds of frozen frame.

## piece_manifest

{piece file name: (leg number, target waypoint id)} from the `*_pieces.json` plans the renderer wrote in `folder`
(route2vdo `_write_piece_plan` records the leg number in each). A plan from an older render has no leg number and is
not listed: its legs are found by file name (`piece_leg`).

## piece_entry

(leg number, target waypoint id) of a leg piece from the renderer's plan, or None for a piece of an older render.
`source` may be a "_padded" copy: the plan names the original.

## _fit_piece_to_narration.needed

The narration starts `offset` seconds into the clip (after the
silent lead-in, see cliptiming.py), so it ends at
offset + target_dur, and the clip should outlast it a little
(END_BUFFER_SECONDS) - that's what the clip must cover.

## compute_leg_narration_splits

Groups `video_paths` (Step 4's silent per-leg output, pre-subtitle-
burn) by their embedded leg number. For every leg with more than one
piece, resolves each piece's own "target" waypoint (see route2vdo.py's
"_pieces.json" sidecar) and, if needed, pads that piece's video to
cover its target's full narration length.

`waypoints`: job_config's raw "waypoints" array (with each entry's own
stable "id") — resolves a piece plan's "target_waypoint_id" back to
that waypoint's RAW 0-based position, i.e. its index into
`audio_paths`/`subtitle_paths`.

Returns (updated_video_paths, splits): `updated_video_paths` is
`video_paths` with any padded piece swapped in for its original, and
`splits` maps {final_video_stem: (audio_path, subtitle_path)} for every
piece that got its own target narration resolved — a leg with no
resolvable plan (or only one piece) is left entirely alone, so its
caller falls back to the old shared-departure-audio behavior.

## compute_leg_narration_splits.(line 220: `for leg_num, piece_indexes in legs_by_number.items`)

Every leg (not just ones a connectToRoute stop-by cut into several
pieces) is resolved the same way: narration is DESTINATION-based, so
even a plain single-piece leg plays its own destination waypoint's
narration during the walk toward it, never the departure's -- this
is what stops a leg's own destination narration from playing AGAIN
(duplicated) when the NEXT leg departs from that same waypoint.
