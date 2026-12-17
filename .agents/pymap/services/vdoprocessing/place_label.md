# services/vdoprocessing/place_label.py

Notes moved out of `services/vdoprocessing/place_label.py`, by the name they explain (first line numbers as of the move).

## module

An attraction clip's place-name label, recorded beside the clip as <clip>.label.json.

When the label rides on the editor's text track (tuning.ATTRACTION_LABEL_ON_TEXT_TRACK)
the clip is finalized without it and the sidecar says so; the timeline then
adds a text item for it. Clips finalized before that have no sidecar and keep
their burned-in label, so they never get a second one.

## DEFAULT_PLACE_LOOK

The look of today's burned label (tuning.ATTRACTION_LABEL_*: libass 288-line
units x 3.75 = 1080p px): top-left, bold, thin outline, shown the whole clip.

## place_text_item

A text-track item for a place name, in the project's saved look
(settings.place_label_look, set by the editor's "Apply to all") or the default.
