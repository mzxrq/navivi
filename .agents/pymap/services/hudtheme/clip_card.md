# services/hudtheme/clip_card.py

Notes moved out of `services/hudtheme/clip_card.py`, by the name they explain (first line numbers as of the move).

## module

An attraction clip's place name as a themed card: a picture kept in the project, which the timeline's place
item carries so the editor shows it and the export lays it over the clip.

## place_picture

{"path", "x", "y", "width", "height", "text"} of the card for a clip `frame` px big; {} when the layout
hides it; None when the name stays plain text (a classic project, or the card could not be drawn).
With `"place": {"anim": "wipe"}` in the layout it also carries `anim` and `animOut`: "wipe" (opens left to right, closes back).

## banner_pictures

The user-made banners that show on attraction clips ("on": "stops" / "both"), each as the place card is:
{"name", "anim", "path", "x", "y", "width", "height"}. The stop's number, travel mode and photo fill the items that
ask for them; counters have nothing to count on a stop and are left out. [] for a classic project.
