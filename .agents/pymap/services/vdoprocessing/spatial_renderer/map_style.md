# services/vdoprocessing/spatial_renderer/map_style.py

Notes moved out of `services/vdoprocessing/spatial_renderer/map_style.py`, by the name they explain (first line numbers as of the move).

## module

The "map" overview (settings.overview_style "map"): the walk overview, with each main stop's photo popping up
big and then sliding over to its leg card (from → to, distance, time, mode, climb). The slide itself is drawn
by GraphicsEngine.render_popup_box (see popup_box.slide_to_card); this gives each stop its card.

## attach_leg_cards

Stamps "leg_card_bgr" (BGR, CARD_SIZE) on every main stop's data that ends a leg, and a bigger card
scale; stop-bys that aren't on the route keep the plain small card.
