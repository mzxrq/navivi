# services/vdoprocessing/pydeckrecorder/leg_card_plan.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/leg_card_plan.py`, by the name they explain (first line numbers as of the move).

## CARD_GAP

108px, not 64: the pin's own name label floats ABOVE the pin (pin_icons.label_offset's own clear_above=64 band) with
its own ~34px height on top of that -- 64 only cleared the pin itself, so the card's bottom edge sat on the label.

## card_timing

`quick` (the at-arrival photo): a brief pop-in and an immediate grow - a transition, not a beat to sit on.
`hold_seconds` replaces the stop's own freeze AND the POPUP_MIN_DISPLAY_SECONDS floor: its one caller wants a
hold shorter than that (tuning.RESIDENTIAL_ARRIVAL_POPUP_HOLD_SECONDS).

## default_card_spot

Directly above the pin, kept on screen. The card has the FRAME's aspect ratio, not the photo's: with
object-fit cover, a box changing shape while it grows shows a different crop partway through.

## leader_end

A short stub toward the pin, not a line all the way: the pin and its label are drawn on the canvas BELOW this
overlay, so a full line crossed over both.
