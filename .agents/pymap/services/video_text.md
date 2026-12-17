# services/video_text.py

Notes moved out of `services/video_text.py`, by the name they explain (first line numbers as of the move).

## module

Text drawn into the video (HUD, cards, intro/outro labels), one catalog per language.

Catalogs are assets/config/labels_<lang>.json; a new language is one more file, layered over
Japanese then English so a missing key never breaks a render. The language comes from the
project setting `video_text_language` ("auto", "ja", "en", ...). "auto" follows the job_config's
top-level `map_language`, which the app writes from its UI language on every save; a config with
no `map_language` (saved before the app wrote it) stays Japanese, so old projects keep their look.

## strip_waypoint_prefixes

Removes the start/arrival prefix render_step puts on a stop's label, whichever language wrote it.

Japanese strips as it always did (anywhere in the text); other languages only at the very start,
because a bare word like "Arrival" can be part of a real place name.
