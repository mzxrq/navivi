# services/vdoprocessing/pydeckrecorder/leg_triggers.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/leg_triggers.py`, by the name they explain (first line numbers as of the move).

## plan_triggers.(line 33: `for lm, sq_dist in sorted(_stopby_candidates, key=`)

Assigned nearest-landmark-first, each claiming the closest
frame index not already taken -- two connected stop-bys
close enough together to share the same idxmin() used to
both just get `stopby_triggers[idx] = lm`, so the second
one's write silently clobbered the first: that waypoint's
photo pause never fired at all, only the other one's did
(at ITS OWN, different marker position) -- looking exactly
like "the popup shown isn't for this waypoint".

## plan_triggers.pip_triggers

Unconnected landmarks with their own photo (the route only
passes NEAR these -- see `landmarks` docstring): a small
pip card pops in beside the marker as the walker nears it
and fades back out, via `_play_stopby_photo_pause`'s own
`pip_only` path -- brief, no fullscreen growth, no leg
cut, unlike a connected stop-by's arrival. Shares the same
nearest-index assignment as stopby_triggers above (and the
same taken-index set, so a landmark sitting right beside a
connected stop-by's own trigger point never clobbers it).

## plan_triggers.waiting

Street view cards with {view} cues pop in on the voice instead (below): the n-th second of the
current piece's narration, counted from where it starts in the clip.
