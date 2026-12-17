# services/vdoprocessing/videopipeline/outro_step.py

Notes moved out of `services/vdoprocessing/videopipeline/outro_step.py`, by the name they explain (first line numbers as of the move).

## module

Final step: build the end-of-video "places visited" outro (scrolling cards
by default, or the single-frame grid).

## _route_frame_size

The frame size most of the project's route clips have - what the
final export sizes the whole video to (see VideoExporter._timeline_size)
- so the outro can be drawn at that size instead of being stretched up
to it. None when there are no route clips yet.

## _edited_heading_sizes

{"title_size", "subtitle_size"} of the outro text item as the timeline editor left it (the scrapbook keeps
that much room above its cards); {} when there is none.

## title_layer

The text item drawn by the export's own renderer (write_caption_ass + ffmpeg's subtitles filter) as an RGBA
image: rendered on black and on white, its alpha is what the two differ by. None when it can't be drawn.

## _outro_heading

The intro's words with the outro's own look: text styles settings.outro_*_style (never the intro's;
unset = the defaults), the box behind the title settings.outro_header_height (1080-line px) / outro_header_color.

## outro_text_item

The scroll outro's kicker + title + subtitle as a text-track item over its pinned box, ending where
the logo end card starts (`trim_end` seconds before the clip's end; the timeline uses it). None when
the outro is off or not a scroll (the grid burns its text).

## outro_text_item.has_route

The cards scroll the full frame, so the box behind the title is what hides them. It starts as tall as
the title block (the old pinned box); settings.outro_header_color / outro_header_height seed it and
the timeline editor's "Box behind" changes it.

## render_outro_clip

Builds the project's outro clip: the project name plus a numbered
card for every waypoint with a popup image (scrolling, or one held grid). Returns None (never raises) if there are no waypoints with an
image or generation fails — an outro is optional, not something that
should hard-fail a pipeline run.
