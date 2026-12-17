# services/localization/intro_lines.py

Notes moved out of `services/localization/intro_lines.py`, by the name they explain (first line numbers as of the move).

## module

The two on-screen lines of a text-led intro (settings.intro_style "cinematic" / "documentary").

The user's settings.intro_lines win. Otherwise the project's script model writes them once, cached in
.navivi/intro_lines.json against the inputs so a rerender keeps the same lines; with no model (or a
bad answer) a fixed template is used.
