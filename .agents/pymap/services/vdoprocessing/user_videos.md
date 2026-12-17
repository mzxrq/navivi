# services/vdoprocessing/user_videos.py

Notes moved out of `services/vdoprocessing/user_videos.py`, by the name they explain (first line numbers as of the move).

## module

A waypoint's own footage as its attraction clip, in place of an AI-animated photo.

The user's videos are normalised (silent, H.264), then fitted to the narration by the same
machinery photo clips use (hold the last frame / trim, scale to the project size, place label).
With "keep its sound" on, the footage's audio is written beside the clip as `<clip>.orig.wav`
(same length as the clip); timeline_step lists it as the segment's extra audio and the exporter
mixes it under the narration. Sound is off unless asked for.

## replaced_photos

How many of a stop's first photos its videos take the place of. Never all of them: the last one is there to
fill the narration the footage leaves.

## photos_kept

The stop's photos that may still get a clip of their own: each of its videos takes the place of one, from the
first. One video and three photos = the footage, then photos 2 and 3.

## footage_shares

Seconds each part of a stop's clip stays on: every video its own length, then the photos split the narration
that is left. Fewer entries than videos + photos = the photos at the end are not needed. None without a
narration or a readable length.

## write_original_sound

`parts` = (video whose sound to keep, or None for silence; seconds), in the clip's own order.
Written to `final`'s length, so the exporter can mix it straight under the narration.
