# services/imageconvert.py

Notes moved out of `services/imageconvert.py`, by the name they explain (first line numbers as of the move).

## module

HEIC/HEIF photos (what iPhones save) to JPEG.

The webview cannot show HEIC and the pipeline reads photos with Pillow/OpenCV, so a HEIC photo is converted when it
is imported. The EXIF block is kept (the app reads each photo's GPS position from it) and the pixels are rotated
upright, with the orientation tag reset so nothing turns it a second time.

## photo_to_clip

`src` held still for `seconds` as an mp4 in `out_dir` (never over an existing file), for the timeline's media
panel. Upright, fitted into 1920x1080: the export takes the size most clips have, so a photo's own size could
become the whole video's. Written under a hidden name first: the panel lists the folder
while it is written, and the webview keeps the half file it read ("This video cannot be read").

## convert_images

Converts every HEIC/HEIF file in `paths`. Returns {"images": {source: jpeg}, "failed": {source: reason}};
files that are not HEIC are left out of both.
