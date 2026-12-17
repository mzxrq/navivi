# services/hudtheme/model.py

Notes moved out of `services/hudtheme/model.py`, by the name they explain (first line numbers as of the move).

## _theme_folders

id -> folder of every "theme" add-on, the built-in ones (services/addons/builtin) first; a user add-on of the same
id replaces the built-in one.

## builtin_theme_folders

The built-in themes' folders in id order, whether or not a user add-on replaces one: the render fingerprint hashes
their files (layout.fingerprint).

## _on_panel

What is drawn on the banner panel follows the panel, so a light or custom panel stays readable:
edge is the words' color, line the icons' ink on their disc.

## load_theme

A theme's colors and artwork; `dark` lays its "dark" colors over them (the project's light/dark setting).
`scene` names a picture to show instead of the theme's own, with its pattern and outro backdrop if it has them.
`palette` ({"colors", "mode_colors"}: a custom theme, saved with the project) is laid over whatever results.

## stopby_marks

How many stop-bys each leg has, in route order -> each leg's marks, "+1", "+2" … counted on through
the whole route (a plus, so none reads as a numbered stop).

## notice_colors

(body, text) RGBA for the app's stop-by / closed banners (engine.hud.stopby_notice_colors); None in the light
themes, which keep the app's white card.

## route_segments

The route as runs of one travel mode, each with its numbered stops. `cum` is the distance at each
path point and `modes` that point's mode.
