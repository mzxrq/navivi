# services/vdoprocessing/photo_sharpen.py

Notes moved out of `services/vdoprocessing/photo_sharpen.py`, by the name they explain (first line numbers as of the move).

## module

A sharpened copy of a photo, for the picture ComfyUI animates (settings.upscale_popup_images,
the editor's "Sharpen photos"). A photo the upscale step already enlarged is sharp enough and is
left alone; a photo that was big enough to skip it is only sharpened here.

## sharpened_photo

The cached sharpened PNG of `path`, made first if needed; `path` itself when it is already an
upscaled copy or anything goes wrong.
