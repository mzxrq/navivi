# services/vdoprocessing/spatial_renderer/card_spots.py

Notes moved out of `services/vdoprocessing/spatial_renderer/card_spots.py`, by the name they explain (first line numbers as of the move).

## module

The overview's cards placed freely round their pins (docs/OVERVIEW_RULES.md 8.18, approved 2026-11-27).

Every card is one given size. No card covers the route line, a pin, a panel or another card. A leader (a straight line
from a pin to the nearest point of its card) is at most OVERVIEW_CARD_MAX_LEADER_PX long, crosses or lies on no other
leader, passes under no card and over no other pin. A leader runs over the drawn route (`route_line`) only when no
arrangement is found without it (_keep_off_route). A card prefers the side facing away
from its group of pins. `place_cards` returns None when it finds no such arrangement at that size.

The search is deterministic and bounded by counts (never by time: the same inputs must give the same video).

## _crosses

Which of the leaders p1-q1[k] cross, or run within a few px of, the leader p2-q2. Leaders from pins that are
close together anyway are compared only away from their starts.

## densify

A drawn route resampled every `step` px: a ferry leg is one long segment whose own points are only its ends,
so a card on the middle of it counted as covering no route.

## place_cards

One card_w x card_h box per pin (card_w: one width, or one per pin), in pin order, or None. `reserved` are the frame's panels; `route` the
route line's pixel points, dense enough that none of it hides between two; `others` the pins that get no card
here, which cards and leaders keep off all the same.

## _keep_off_route

`_relax_onto_route`, then each card still across the route in turn forced onto a clear leader, kept whenever
fewer leaders cross that way: relaxing one card at a time can give up on the wrong one.

## _relax_onto_route

An arrangement where every card that has a spot with a leader clear of the route uses one. A card is let
across the route again, one at a time, only while no arrangement is found without it.

## _spots

(boxes, leader ends) of every clear card spot within a leader's reach of `pin` whose leader passes over none
of the `others` pin heads.

## _crosses_route

Which leaders (pin to each of `ends`) run over the route line: sampled along their length, past the pin's own
start (the pin stands on the line).

## _preferred

The spots best first: the shortest leader, plus a charge for pointing back toward the group's middle and a
big one for a leader over the route line (a card goes round to the other side while it can).

## _deal

({pin: box}, None) with each pin, in `order`, on its best spot that leaves every later pin a spot; or
(None, the first pin left with none).
