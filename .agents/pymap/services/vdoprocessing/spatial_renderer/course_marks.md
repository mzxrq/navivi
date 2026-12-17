# services/vdoprocessing/spatial_renderer/course_marks.py

Notes moved out of `services/vdoprocessing/spatial_renderer/course_marks.py`, by the name they explain (first line numbers as of the move).

## CourseMarks._course_ripples

(time, x, y, color) of each ring: every stop-by and closed place as it comes up, the start as the trace
gets back to it, and from the permit warning to the end, again and again, the places it is about.

## CourseMarks._course_notice_callouts

The stop-by and closed-place callouts, or None when the video has neither. Their banners are added to the
boxes the spotlight keeps off.

## CourseMarks._course_notice_callouts.turns

A notice waits for the first of its own places to show its card (its big red x; the pin dot alone is easy to
miss): up any earlier, the closed one read as being about the stop-bys appearing just then.

## CourseMarks._zoom_card_place

(x, y, scale) of a card's spot while zoomed, at the zoom's closest view (kept for the whole zoom, so the card
follows its pin without jumping). Every card in view during one zoom is placed together (_place_zoom_cards).

## CourseMarks._course_zoomed_map

The map layer of a zoomed frame, drawn on the map at `view` instead of cropped from the base frame: the
route, trace, pins and walker at their zoomed places but their own size, and the cards at their own size,
fading from their spots to clear ones by their zoomed pins and back; a card whose pin is out of the zoomed
view is gone meanwhile (zoom_card_alphas).
