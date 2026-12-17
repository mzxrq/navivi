# services/vdoprocessing/pydeckrecorder/leg_followers.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/leg_followers.py`, by the name they explain (first line numbers as of the move).

## module

Follow-up cards: off-route stop-bys shown without walking, in order, right after the stop they pop up at
("pops_after": "" = the departure stop, else that connected stop-by's waypoint id).

## _quiet_card

Extra arguments for a stop-by (or closed place) with nothing to tell: its photo pops up as a card and fades,
never fullscreen, the way a normal stop with no narration already behaves. Its leg is still cut.

## Followers

The leg's follow-up cards and what showing them touches. A camera here is (lon, lat, zoom): the walk's own
moves between stretches, so each call is told where it is now.

## Followers._banner_to

The next-stop card turns to the stop-by popping up without a walk to it (a place the card does not list,
a closed one, changes nothing).
