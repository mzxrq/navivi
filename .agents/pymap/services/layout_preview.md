# services/layout_preview.py

Notes moved out of `services/layout_preview.py`, by the name they explain (first line numbers as of the move).

## module

One frame of a page as the video would show it, from the editor's unsaved layout: the same ffmpeg graph
(page_compose) and the same banner cards, over the project's own footage and sample figures. Before there is
footage or a photo it draws stand-ins, so a new project previews too.

## overlay_picture

A banner or text for the timeline editor, drawn to a PNG in the project: {"path", "width", "height"}, the size in
px of a 1080-high frame (the file is twice that, so it stays sharp at 4K). Drawn like a layout-editor banner, in the
project's theme (the first one for a classic project); "text" is the same card without its panel.

## preview

{"job_config": path, "page": leg|stop|overview|ending, "layout"?: ..., "hud"?: ..., "kind"?: normal|stopby|closed}: {"image": data URL}.
With "overlay" instead of a page: `overlay_picture` (the same utility mode, so it never stops a running render).
