# services/vdoprocessing/outro_themed.py

Notes moved out of `services/vdoprocessing/outro_themed.py`, by the name they explain (first line numbers as of the move).

## module

The themed scroll outro: one place at a time, held, then every box cross-fades to the next at once.
Used for a project with a themed hud.json; otherwise outrocard.py draws its own scroll.

## _GROW_JS

A description keeps its size: its box grows with it, from 3 lines to the 7 that still fit the screen. The boxes
(152 to 440 down, further with a description) then sit a little under the banner (bottom 152), less so if too tall.

## themed_screens

Every stop in route order, described or not; `stopbys` (stops skipped in video export too) and `closed`
places as the outro storyboard says. A place come back to gets one screen: the visit with the description.

## _photo_uri

The photo as a data URI at the size it is shown (the page loads no files); "" for the theme's picture.
`whole`: uncropped, for a theme's own page, whose boxes have other shapes.

## title_lines

`heading` with the banner's lines in the storyboard's order: "location", "title", "subtitle" or "none" on
each of top (small), center (large) and bottom (small); any other word keeps that line's usual one.
