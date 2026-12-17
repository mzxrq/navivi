# services/vdoprocessing/storyboard.py

Notes moved out of `services/vdoprocessing/storyboard.py`, by the name they explain (first line numbers as of the move).

## module

The storyboard of each overview style: one built-in add-on per style (addons/builtin/{walk,map,course}/storyboard.json).
storyboards/ keeps the other boards, which are not styles: finale.json, leg.json, outro.json.
The renderers read these flags and beat timings instead of comparing the style name, so a style's storyboard is
changed in its file. An unset or unknown style uses walk.

ending_pin_shape: the pins in the ending zoom into the start (or end) point - "dot", or "teardrop" (with the
overview's S / 1 / +1 labels). Any other value is a dot.
cluster_zoom: true or false (the default) - whether the camera zooms in on a cluster of stops while the trace or the
walker passes it.
cluster_min_stops: this many stops or more, each within a pin's width of the next on screen, make a cluster.
sub_course_slot: where the sub course plays - "after_totals", or "before_stopbys" (Whole route first, whose
stop-bys then wait for it). Both come after the totals card.

timings, in seconds (a project setting of the same overview_* name, where there is one, wins):
  all     sub_course_seconds (the sub course's walk), cue_wait_seconds (wait at a stop whose cue starts a
          sentence), max_leg_seconds (longest leg on screen), intro_clean_hold_seconds (clean map before the card)
  map     map_photo_seconds (the big photo), map_slide_seconds (its slide to the leg card), map_min_stop_seconds
          (shortest stand at a stop: photo, slide, then time to read the card)
  course  open_zoom_seconds (ease out to the whole map), stats_slide_seconds (totals card slides in)

## _from_addon

An add-on's storyboard.json, or None (with a warning) when it cannot be used: a missing or unknown key, or a
bad value, is a TypeError / KeyError / ValueError here. The stamp is in the key so an edit is read again.
shortcut: only the keys are checked, not their types; check them if add-on authors trip over it.

## FinaleBoard

storyboards/finale.json: pin_shape "teardrop" / "dot", card_style "pill" / "popup", shrink_without_voice
(false: when the end stop has no attraction narration, no fullscreen photo shrinks; the map holds the photo's
pop-up card on its pin, then pulls back) and hud
"overview" (the overview recap's title, totals, travel modes and route strip, for a project with a hud.json)
or "summary" (the plain totals card). include_stopby_waypoint / include_closed_waypoint: whether every
stop-by / closed place gets its pin and card, on the route or off it.

## OutroBoard

storyboards/outro.json, for the themed scroll outro: include_stopby_waypoint / include_closed_waypoint,
whether stop-bys (and stops skipped in video export) / closed places get a screen; title_top / title_center /
title_bottom, what each line of the title banner says (outro_themed.title_lines).

## LegBoard

storyboards/leg.json: what of the leg before stays on screen, fading out, while the camera slides into the
next leg: its route line, its start pin and that pin's name.
