# services/page_layout.py

Notes moved out of `services/page_layout.py`, by the name they explain (first line numbers as of the move).

## module

Page layout: the sections (background layer) on the 16:9 frame, in fractions of the frame (0-1).

HUD banners are not here: they live in hudtheme/layout.py (`hud.json`). No sections = today's video, full-frame clips
one after another.

## leg_frame

(width, height) px to render a leg at so the map fills its section's own shape (a half of the frame is tall), the
route centered in it; None when the leg stays 16:9 (no layout, no leg_video section or several of them).
