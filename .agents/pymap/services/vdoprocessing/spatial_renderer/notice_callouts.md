# services/vdoprocessing/spatial_renderer/notice_callouts.py

Notes moved out of `services/vdoprocessing/spatial_renderer/notice_callouts.py`, by the name they explain (first line numbers as of the move).

## module

The course overview's stop-by and closed-place notices, shown like the permit warning: the map dims except round
the places concerned and the notice sits beside the biggest group of them. The closed notice cross-fades in over the
stop-by one.

## _free_spot

The spot for a `size` notice that covers nothing in `avoid`; among those, the least of the route, then the
nearest to `pin`. Every spot is tried. With no clear one at all, the one covering least.

## NoticeCallouts

`kinds`: (kind "stopby" / "closed", the time it comes in, [(card index, pin, card box or None)]), in time
order. `avoid`: the HUD, every card shown by then and every pin, none of which a notice may cover; `route`: the
line, covered only if there is no other room.

## NoticeCallouts.draw

`shown`: card indices drawn now; `lit`: another box to keep bright (the spotlight card); `hide` 0..1: how
far the permit warning has taken over.
