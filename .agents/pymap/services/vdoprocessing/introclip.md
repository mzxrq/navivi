# services/vdoprocessing/introclip.py

Notes moved out of `services/vdoprocessing/introclip.py`, by the name they explain (first line numbers as of the move).

## module

Intro clip generator: picks waypoint popup images in route order, renders
a slow Ken Burns zoom-in over each, crossfades them into one slideshow, and
burns the project's name centered on top — used as the first clip in a
project's video.

Standalone (no dependency on VideoEditor/JobConfig) — reuses SubtitleStyle's
libass force_style formatting (services/localization/subtitle.py) and
FFmpegManager's binary resolution (services/tts/ttsengine.py) rather than
duplicating either. The zoom geometry (cover-fit crop + ease-in-out) mirrors
local_pan_generator.py's, kept as a small standalone copy here rather than
importing that module — it pulls in torch/diffusers/transformers at import
time for its (unrelated) AI-outpaint path, which would be a heavy, slow
dependency to load just for three lines of crop math.

## _TITLE_STYLE

Centered, bold, larger than a normal subtitle line — this is a title card,
not a caption. Keeps the same outline/shadow approach as SubtitleStyle's
default so it stays readable over any busy background photo.

## _read_image_safe

cv2.imread chokes on non-ASCII Windows paths — read the bytes
ourselves and decode, same workaround graphicengine/base.py uses.

## _read_image_safe.(line 86: `try:`)

[HACK] [Animation] cv2.imread can't handle non-ASCII Windows paths; decode
from an in-memory buffer instead of letting it open the path itself.

## _cover_fit

Largest out_aspect-shaped region that fits inside an sw x sh image —
i.e. the crop size for a center-crop "cover" fit (no letterboxing).

## _render_zoom_in

Renders a Ken Burns move over a still image: the visible crop goes from
zoom[0] to zoom[1] (ease-in-out) while its centre drifts by `pan` (a
fraction of the free crop room, from -pan to +pan), then dims/desaturates.

## _render_clip_slice

`duration_sec` from the middle of a video clip (its own camera move is the motion), cover-fit to
the intro size, dimmed and desaturated; held on its last frame if the clip is shorter.

## _crossfade_chain

Chains N same-resolution clips (durations[i] seconds each) into one
video, each crossfading into the next via ffmpeg's `xfade` filter. Raises
RuntimeError on failure — the caller decides how to handle that.

## _crossfade_chain.(line 202: `shutil.copy2(clip_paths[0], output_path)`)

[NOTE] [Transition] A single clip has nothing to crossfade into — skip
straight to a copy rather than building a degenerate one-input filter graph.

## _crossfade_chain.filter_parts

[NOTE] [Transition] Each xfade offset is computed against the running
cumulative timeline, chaining N clips through N-1 successive xfade filters.

## stacked_line_ys

(kicker_y, title_y, subtitle_y) centres. Title + subtitle sit as they always
have; a kicker goes above the top line and the whole block shifts down by half
that gap. Mirrors stackedLineYs in src/utils/textStyle.ts.

## apply_line_margins

`ys` (kicker, title, subtitle centres) with each shown line's "space above" (`margins`, 1080-line px,
may be negative) added to it and to every line under it. A top block keeps its first line where it was
(that line's own margin moves the whole block down), a bottom block keeps its last line, a middle
block stays centred. Mirrors applyLineMargins in src/utils/textStyle.ts.

## text_block_center_y

Vertical centre of a title + subtitle block placed at the top, middle or
bottom of the frame, `margin_px` from that edge. The block's height follows
title_events' stacking; kicker_size > 0 adds a kicker line above.
Mirrors textBlockCenterY in src/utils/textStyle.ts.

## line_motion

(animation, delay) for the title or subtitle line. A line's own setting
wins; else the item-wide "fade"/"none"; else the intro's: the title pops in
at once, the kicker fades in with it, the subtitle rises in
INTRO_SUBTITLE_DELAY_SECONDS later (at once when it's shown alone).
Mirrors lineMotion in src/utils/textStyle.ts.

## title_events

(start, end, text with override tags) for a title + subtitle block (plus
an optional small kicker line above) whose `align` edge (left/center/right)
sits at cx, centred vertically on cy.
Each line has its own animation ("pop", "rise", "fade", "none") and enters
`delay` seconds after the item starts, leaving as long before it ends
(title_motion / subtitle_motion / kicker_motion: {"animation", "delay"}; see line_motion).
`margins`/`position`: see apply_line_margins.
Used by the intro and by text items on the editor's text track.

## title_events.clean

Braces open override tags and backslashes start escapes — strip them
from arbitrary project-name text rather than escaping.

## _write_title_ass

Writes a throwaway .ass (not .srt) spanning the whole intro, with the
animated title + subtitle from title_events.

## _write_logo_badge

INTRO_LOGO_FILE under a small "Powered by" line on a white rounded
badge, as a PNG for ffmpeg to overlay; None when unset or unreadable.

## fitted_layout

(photos, seconds per photo) for an intro of `duration_sec` from up to
`available` photos: about INTRO_PER_IMAGE_SECONDS each, at most
INTRO_MAX_IMAGE_COUNT, each long enough for its crossfades.

## cued_layout

[(photo or None for a free pick, clip seconds)] for {photo:X} cues at `cuts` [(seconds, photo)]: each
photo crossfades in starting at its cue. Before a late first cue a free photo shows; cues closer than two
crossfades to the previous one (or to the end) are dropped.

## generate_intro_clip

Picks up to INTRO_IMAGE_COUNT distinct waypoint popup images
(a fresh pick every call), renders a slow zoom-in over each, crossfades
them into one slideshow, and burns project_name centered on top with a
fade in/out at the very start/end. Returns the output path, or None
(logged, never raises) if there are no waypoint images or generation
fails — an intro is a nice-to-have, not something that should hard-fail
a pipeline run. `duration_sec` fits the intro to that length (the overview
voice's opening, see intro_step.plan_intro_seconds). `photo_cuts` [(seconds,
photo)] (the opening's {photo:X} cues) choose the photos and when each comes in.

## generate_intro_clip.total_sec

[NOTE] [Animation] A picture failing to read shrinks the slideshow, so the total
is counted over the clips that actually rendered.

## _render_intro_zooms

Zoom clip per readable photo; appends to `raw_paths` / `rendered_secs` as it goes (the caller's
cleanup must see the files written before a failure).

## _finish_intro

Fade from/to black + the logo badge over the joined scenes, written to a temp file and swapped in.
Cut to exactly `total_sec` (padded with its last frame if the joins came out a frame short): the
overview voice is shifted by the intro's length, so a frame's wobble would re-render the overview.

## _frame_at

A photo, or the frame `fraction` of the way into a `length`-second video (through ffmpeg: cv2
can't open non-ASCII paths).

## pick_scenes

[close-up, wide, middle...]: the most detailed source, the plainest, then a mid one for the title
scene; sources repeat when there are fewer than `count`.

## plan_shots

The sources a scene of `seconds` plays: `main`, plus clips taken from `pool` (busiest first; the
close-up scene takes from the busy end, the wide one from the plain end, others from the middle)
until every shot's equal share fits inside its clip, but never below INTRO_MIN_SHOT_SECONDS a shot (a short
clip then holds its last frame instead). Takes them out of `pool`.

## raw_footage

One kept raw generation (raw_<clip stem>_<key>.mp4, beside the clip) per stop: the camera move
alone, with no label, hold or slow-move tail.

## photo_clips

The kept raw clips of a multi-photo attraction clip, one per photo in photo order (its _inputs record's
keys); [] for a one-photo clip or when any is missing. The finished clip changes photo partway, so a slice
of it in the intro could show one photo for a moment and then swap; these show one photo each.

## _scene_sources.clips

The finished attraction videos (colour-matched, framed by the stop's camera preset). Older ones
have the place name burned in; those stops use their kept raw generation instead.

## styled_scenes

INTRO_STYLE_SCENES[style] lasting `duration_sec` (the overview voice's opening, see
intro_step.plan_intro_seconds). `cuts`: intro seconds where scene 2, 3... take over (the voice's
{scene} cues), each crossfade centred on its cut; fewer cuts than scene changes: the scenes after
the last cut share the rest of the intro by their usual lengths. Without cuts every scene stretches
by the same factor. Cuts that leave a scene shorter than two crossfades are ignored.

## scene_overrides

{scene index: [(seconds into the scene, source)]} for {photo:X} cues: the scene a cue falls in plays that
stop's attraction clip, else its photo, from the cue on; two or more cues in one scene play one after another.

## cued_shots

[(source, shot seconds)] for a scene of `seconds` with cues [(seconds into the scene, source)]: the first
plays from the scene's start, each later one crossfades in at its cue. A cue that would leave a shot shorter
than INTRO_MIN_SHOT_SECONDS (or two crossfades) is dropped. The shots, crossfaded, last exactly `seconds`.

## generate_styled_intro

`photo_cuts` [(seconds, photo)] ({photo:X} cues) choose the footage of the scene each falls in.
`photo_motion` False (settings.intro_photo_motion): photos are held still; video clips keep their own move.
A text-led intro (tuning.INTRO_STYLE_SCENES[style]): a close-up scene, then a wide one, from the
attraction clips (else the waypoint photos), crossfaded, faded from/to black, with the logo badge.
The lines ride on the timeline's text track (intro_step.intro_text_items). None (logged) on failure.

## _survey_sources

(edge densities, held-photo frames, lengths) of the scene sources; a held-photo clip is drawn like a
photo (zoom/pan) and never runs out.

## _render_scene

Renders scene `idx` to its `.intro_raw_<run>_<idx>.mp4` (its shots crossfaded when there are several);
False when a photo can't be read. Appends every file it writes to `raws` for the caller's cleanup.
