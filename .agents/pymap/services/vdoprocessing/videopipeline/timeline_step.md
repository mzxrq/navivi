# services/vdoprocessing/videopipeline/timeline_step.py

Notes moved out of `services/vdoprocessing/videopipeline/timeline_step.py`, by the name they explain (first line numbers as of the move).

## line 24: `from .leg_pieces import _RESIDENTIAL_LEG_RE, piece`

Residential-leg clip's embedded 1-based departure-waypoint RAW position
(matches waypoints.py's chunk_filename and render_step.py's own
RESIDENTIAL_LEG_RE) — used to look up that leg's narration by position
instead of a blind per-clip counter, which stop-by leg-merging (a leg can
skip over a merged-away stop-by) would otherwise throw out of sync with
audio_paths/subtitle_paths.

## _OVERVIEW_FILENAME

Overview clip's fixed filename — hardcoded the same way in
route2vdo.py/overview.py (no shared tuning.py constant for it).

## _unvisited_stopbys

0-based positions of waypoints the walker only passes (unconnected
stop-bys, and waypoints skipped in video export) and return stops (their leg ends on a photo card): no
attraction clip.

## _piece_target

0-based position of the waypoint a leg piece walks toward, from the
leg's _pieces.json (written by route2vdo.py), or None if unknown.

## _clip_length

Clip length as the editor and exporter lay it out: video, held for the narration and the
exporter's AUDIO_END_HOLD_SECONDS after it (each track's `duration`, which the export then uses as is).

## _group_route_clips

The route clips sorted into the intro, the overview, and the legs (by leg number, in order of appearance).

Returns (intro pair, overview pair, {leg number: [(source, burned)]}, leg numbers in order).

## _attractions_by_waypoint

0-based waypoint index -> its attraction clips (see _ATTRACTION_RE).

Unmatched entries fall under key -1 and are still shown, just at the
end (right before outro) instead of next to a leg they can't be
matched to.

## _Step

One clip of the legs plan, in play order. `index` is the leg's number (route) or the attraction's 0-based waypoint
(attraction); -1 when the file name has none. `dissolves` is set for a leg whose end view hands over to the next leg
(see `_dissolves_into_next`).

## _legs_sequence

The legs scene's clips in play order: per leg (in travel order) its pieces, each followed by the attraction clip
of the waypoint it walks toward. This is the one place the legs plan reads file names and sidecars.

## _legs_sequence.(line 222: `for skipped in range(start_pos + 1, targets[-1]):`)

Stop-bys the leg passes without a piece of their own come before
it, so the leg is still followed directly by its destination's video.

## _ClipAudio.for_leg.split

A leg cut into multiple pieces (connectToRoute stop-by mid-leg
pause) has each piece's own TARGET waypoint's narration resolved
by leg_pieces.compute_leg_narration_splits, keyed by that piece's
own (possibly narration-padded) stem — source_name here already
reflects that padding, since pipeline.py replaces video_paths
with the padded result before this function ever sees it.

## _ClipAudio.for_attraction.(line 282: `if idx < 0:  # an attraction file with no waypoint`)

[NOTE] [Core] Attraction clips index audio/subtitles directly by
the waypoint index (not a running counter), since attraction videos
aren't necessarily produced in waypoint order. Reads attraction_audio_paths/
attraction_subtitle_paths (the clip's OWN attractionNarration-
only audio — see audio_step.generate_attraction_audio_for_waypoint),
NOT the combined arrival+attraction audio_paths/subtitle_paths
above, which belong to the residential leg's own narration.

## _voice_over_intro_cues

The overview voice starting on the intro (`overview_voice_start` seconds in): its captions go on
whichever of the two clips they fall in (one across the cut is split in two).

## _TrackBuilder.__init__.self.voice_over_intro

The overview voice starting on the intro (overview_voice_start seconds in): it is placed at that
timeline time, and its captions go on whichever of the two clips they fall in.

## _TrackBuilder._audio_for.(line 378: `return self.overview_audio_path, self.overview_sub`)

No per-clip index to look up (there's exactly one overview
clip) — its narration audio is already muxed directly into
the video by render_step.py, this is just recorded here for
the editor UI, same as every other track's audio_path.

## _TrackBuilder._outro_title_item.(line 398: `if has_previous and isinstance(shown.get("box"), d`)

Starts with the outro, its box fading in with the dissolve (below) instead of popping up over the
previous clip's held last frame; as the last cards go under it, it wipes away top -> bottom.

## _TrackBuilder._attraction_text_items

An attraction's place name (when its clip was finalized without it) and its photo credits. A themed
project's name item carries its card's picture (hudtheme/clip_card.py).

## _TrackBuilder._stop_banner_items

The user-made banners meant for attraction clips, as picture text items over the whole clip (the exporter lays
them over the frame, so they work with or without the page layout).

## _TrackBuilder.clip

The clip with everything worked out from its file name and the files beside it (cues and texts relative to it).
`index`: a leg's number or an attraction's waypoint, from the legs plan (`_legs_sequence`); None for the other scenes.

## _TrackBuilder.clip.audio_offset

Seconds the narration starts into the clip (a leg's opening
before the walker moves) - applied at export; 0 otherwise.

## _TrackBuilder.clip.audio_start

Timeline seconds the narration starts at, wherever the clip is
(render_from_timeline mixes it in as unlinked_audio).

## _leg_dissolves

Sets the dissolve between two legs joined at a return stop. Never between a leg and an attraction clip: the leg
ends on the clip's own first frame (route2vdo.py). Two legs joined at a return stop share their camera there
(pedestrian.py `end_view_path`): the dissolve only swaps the route lines and cards over the same map.

## scene_clips

The finished `Clip` of the intro, overview, finale or outro scene (none when `path` is None): its narration,
captions and texts worked out. The overview voice that starts on the intro is shared by two scenes: both read the
same `overview_voice_start`, `overview_audio_path`, `overview_subtitle_path` and the intro's `intro_path` from
`narration`, so each takes the captions that fall in its own clip. What the clip dissolves into belongs to the
runner (the next scene). An outro that ends up first in the video has no clip before it to dissolve from: the
runner clears the `fade_in` of its title box then (`has_previous` is assumed here).
shortcut: the kind and the name-based sidecars are read from the file names.

## legs_clips

The legs scene's finished `Clip`s: every leg piece with each attraction clip placed beside the leg that arrives at
it, their narration, captions and texts worked out, and the dissolves between legs. What the last clip dissolves
into (the outro) belongs to the next scene, so the runner sets it.

`narration` is what the earlier stages made: `attraction_videos`, `audio_paths`, `subtitle_paths`,
`attraction_audio_paths`, `attraction_subtitle_paths`, `leg_narration_splits`, `waypoints` (as the run started),
`dissolve_seconds`, `place_label_look`, `photo_credit_look`, and for `scene_clips` also `intro_path`, `intro_audio_path`,
`intro_subtitle_path`, `intro_text`, `outro_text`, `overview_audio_path`, `overview_subtitle_path`,
`overview_audio_offset`, `overview_voice_start`; all optional.
shortcut: the clips are still found by file name (`_group_route_clips`,
`_legs_sequence`); a leg that hands its own order and narration to the scene comes later
(docs/superpowers/plans/2026-12-09-clip-runner.md).

## _leg_cards

A clean leg (its `02_waypoint_NN_*.cards.json` exists; NN is the zero-padded leg number, so leg 1 never matches leg 10) puts
its cards on every clip it was cut into: `cards` (the card file's cards, `states` paths made absolute, `trace` = the card
file's absolute path) and `clip_start` (the k-th clip's `trace.clip_starts[k]`, so the editor reads trace time as
`clip_start + t` within the entry). A leg with no card file ("baked") gets neither key.

## planned
`services/draft_timeline.py` builds the same tracks before the files exist: `lengths` ({path: seconds}), `cues` ({audio path:
subtitle cues}), `targets` ({walk clip: the stop it goes to}) and `places` ({photo clip: its place name}) stand in for what
is otherwise read from the files.
A render passes none, and nothing changes for it.

## _leg_cards.showing

The boxes of a walk fade in (`anim: "fade"`) on the first clip they come up on: a new leg, or a leg going on after a stop clip.
