# services/vdoprocessing/spatial_renderer/overview_intro.py

Notes moved out of `services/vdoprocessing/spatial_renderer/overview_intro.py`, by the name they explain (first line numbers as of the move).

## OverviewIntro._ov_make_intro_cards

The start (and, with a photo, the stop) preview cards, laid out beside their own pins and moved above
them where there is room.

## OverviewIntro._ov_make_intro_cards.(line 51: `self.owner.renderer.layout._layout_recap_popups(`)

Laid out together so they can't overlap, with a wide search radius (the default ~260px settled on spots
overlapping another pin: there is no "stay near the traveler" need on this one-off intro).

## OverviewIntro._ov_play_intro

The intro beats: the map and every pin alone, then the start/stop cards. Returns the frame the walk picks
up from: with cards that stay, the cards faded in at their spots; otherwise they slide in, hold and slide
out onto the clean map. The intro always shows plain pip cards: "fullscreen" is only honored by the
end-of-video zoom (_render_ending_highlight).

## OverviewIntro._ov_play_intro.start_popup["data"]["arrived"]

Pin drawing keys off "arrived" (set the instant a waypoint is reached), not "triggered" (which for other
waypoints only flips after the popup clears the min-trigger-gap cooldown): the start is reached from
frame one. stop_popup is left untouched: temp_ep is only a preview COPY.
