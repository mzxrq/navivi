# services/vdoprocessing/videopipeline/render_look.py

Notes moved out of `services/vdoprocessing/videopipeline/render_look.py`, by the name they explain (first line numbers as of the move).

## module

The route video's look from the project's settings: pin glyphs and colors, line colors per mode,
and the look options handed to the renderer.

## _project_color

Reads one color setting out of job_config.json, as BGR.

The app writes colors as RGB triples (it stores exactly what the color
picker produced — settings.marker_color [59, 130, 246] is #3B82F6, the
blue shown in the editor), while every renderer downstream draws in
OpenCV's BGR. Handing the value straight through — which is what this
used to do — rendered a project's chosen blue as #F6823B orange, i.e.
a configured color came out as its own channel-reversed twin. The
channels are swapped here, at the single point where a project's
settings become renderer config, so there is exactly one place that
knows about the difference.

`default_bgr` is used unchanged when the project didn't set the key:
the defaults live in tuning.py and are already authored in BGR.

## _ARRIVED_COLOR_DARKEN

How much darker a pin goes once its waypoint has been reached, when the
project sets marker_color but no arrived_marker_color of its own: the
two defaults in tuning.py sit about this far apart, so one configured
color still yields the same "deepens on arrival" pairing rather than
leaving every arrived pin on an unrelated stock blue.

## overview_pin_glyphs

{waypoint position: the glyph its pin shows on the overview}: "S" for
the first, "E" for the last, "+1", "+2"... for a stop-by (route_inputs.
stopby_labels; "・" for one with no number), and 1, 2, 3... for the rest in
visit order - the same numbering as spatial_renderer's PinPainter.label_and_color
(S, stop-bys and return stops don't take a number), so a leg's map can show
"pin 1 -> pin 2" exactly as the overview does.

## _leg_pin

One end of a leg's pin, in the overview's colors: S green, E red, a
stop-by brown, a numbered stop the marker color (the darker "arrived"
shade for the pin the leg departs from, which is already visited).

## _arrived_marker_color

The color a pin turns once its waypoint has been reached: the
project's own arrived_marker_color if it set one, else a darker shade
of its marker_color, else the stock default.

## _LINE_COLOR_MODES

Modes drawn with the project's Route Line color, matching the editor.
Flights keep their own accent. "direct"/"draw" alias to walking.

## _mode_line_color_overrides

Per-mode route-line colors as BGR: settings.line_color for every
ordinary mode, then settings.mode_line_colors per mode on top.

## _LOOK_OPTION_DEFAULTS

[NOTE] [Config] Renderer options the "Look of the video" settings reach. Each default equals what the
reader downstream (spatial_renderer/*, route2vdo.py) falls back to, so a project that never sets one
renders as before. They used to be read downstream but never forwarded, so even a hand edit did nothing.

## look_options

The renderer options of _LOOK_OPTION_DEFAULTS, read off the project's settings; the overview's beat
timings default to its storyboard.
