# services/vdoprocessing/camera_pan.py

Notes moved out of `services/vdoprocessing/camera_pan.py`, by the name they explain (first line numbers as of the move).

## module

The waypoint editor's camera presets (WaypointEditor.tsx cameraPans:
none, pan-left, pan-right, pan-up, pan-down, zoom-in, zoom-out) as one
normalised key, shared by every attraction clip generator.

## STILL_PRESET

"none" is not a camera move: the attraction clip is the photo itself, held
still until its narration ends - no ComfyUI/Wan and no pan/zoom generation.

## normalize_camera_pan

"pan-right" / "Pan Right" / "pan_right" / "panright" -> "panright"; "addon:slow-zoom" stays.
A list (one entry per image) gives its first entry; nothing gives "".
