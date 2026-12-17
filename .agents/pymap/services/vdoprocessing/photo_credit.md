# services/vdoprocessing/photo_credit.py

Notes moved out of `services/vdoprocessing/photo_credit.py`, by the name they explain (first line numbers as of the move).

## module

A photo's credit over the attraction clip while that photo is on screen: a text-track item (editable in the
editor) in a small dark box at the bottom left or right. The credit is typed per photo in the stop editor
(waypoint imageCredits[path].text, corner); a photo found online without one shows its author and license.

## credit_items

One item per credited photo of a stop's attraction clip, over that photo's part of it: from one {next} cue
(`cuts`, as img2vdo.photo_shares cuts the clip) to the next, else an equal share. Own footage plays first and
takes the place of the photos it replaces (`photos_kept`), so the rest keep their slot in the clip.
