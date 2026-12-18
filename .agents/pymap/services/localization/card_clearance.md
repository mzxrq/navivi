# Notes: card_clearance.py

## clear_margin
Bottom subtitles move up, top ones down, past every card that overlaps the band x 320-1600 and the subtitle's rows, 16 px clear, repeating for stacked cards. Middle never moves. If the new place would leave the 0-1080 frame the original margin is kept (a subtitle never leaves the frame). Task 6's TypeScript twin reuses the CASES table in `tests/test_card_clearance.py`.

## cards_during
Card overlays (not `hidden`) whose absolute start/end overlap the cue, scaled from their `frame` to 1920x1080. Overlay times are timeline-absolute, the same ones `overlay_pictures` composites with.
