# services/vdoprocessing/vdoexporter.py

Notes moved out of `services/vdoprocessing/vdoexporter.py`, by the name they explain (first line numbers as of the move).

## module

services/video_exporter.py
---------------------------------------------------------------------------
Handles writing frames to video files using FFmpeg or OpenCV fallback.

[REFACTOR NOTE]
Two silent-failure bugs fixed in this pass:

  1. `release()` previously called `self.proc.wait()` and returned
     `output_path` unconditionally — NEVER checking `returncode`. If
     ffmpeg died (bad codec params, disk full, malformed frame stream),
     the caller received a "successful" path pointing at a missing or
     truncated file. The failure would then only surface several stages
     later (e.g. during `concat_from_timeline`'s pre-flight existence
     check, or worse, a downstream ffmpeg concat silently producing a
     corrupt final video) with no link back to the real root cause.

  2. Both stdout AND stderr were piped to `DEVNULL`, so even if we HAD
     checked the exit code, there was no diagnostic text to report.

Fix: stderr is now captured via `subprocess.PIPE` and drained with
`Popen.communicate()` rather than a bare `.wait()`. This matters: per the
Python docs, calling `.wait()` while a child process has a PIPE'd stream
you haven't read risks a classic pipe-full deadlock (child blocks writing
to stderr once the OS pipe buffer is full; you're blocked in `.wait()`
waiting for it to exit; neither side ever proceeds). `communicate()`
reads and waits atomically, so this can't happen. Non-zero exit codes now
raise immediately with the stderr tail attached.
---------------------------------------------------------------------------

## DEFAULT_CAPTION_STYLE

The editor preview's caption: white text on a 60% black box, low in the frame.
settings.caption_style overrides it per project.

## subtitle_band_px

Height (px) of the bottom band a burned caption of `lines` lines can cover
(0 when captions sit at the middle or top). libass scales SRT style values
from its default PlayResY of 288.

## _subtitle_display_text

Wraps to max_chars_per_line, then drops each line's closing 。/、: the mark sits
left in its full-width cell, leaving the caption box wider on the right. Same
rule as subtitleDisplayText in Preview.tsx.

## _wipe_tag

`item["wipe_out"]` s before the item ends, an edge sweeps down from the frame's top to the bottom of a top
box (else the frame's): an animated \clip for each of its events, starting at `event_start` (Preview: wiped).

## _text_box_events

A full-width band behind a text item (`box`: colour, opacity 0..1, height in 1080-line px) drawn at
the item's own edge: top for "top", bottom for "bottom", else centred. Layer 0, under the text. For a
top or bottom item it ends in a soft edge, `box["fade"]` px (default 56) of thinner strips, so whatever
scrolls under it dissolves instead of being cut off.

## _text_item_events.boxed

Layer 1: above captions. Every look is in the event's own tags. A title alone with a background
(a photo credit) sits in a box: the TextBox style's opaque border, coloured by \3c, padded by \bord.

## write_caption_ass

Burned captions as .ass: every cue gets the shared style (settings.caption_style)
with its own `style` overrides on top, so lines can differ in font, colour and place.
`texts` are text-track items (an animated title + subtitle, centred), drawn on top.

## split_card_texts

(text items drawn as their picture, the rest). An item is its picture only while its words are still the
picture's: renamed in the editor, or with the file gone, it is drawn as text again.

## banner_anim

(fade filters or "", overlay position) of a picture coming in at `start` seconds as `anim` and leaving by `end` as
`out` ("fade", "slide"): each over tuning.CARD_ANIM_SECONDS, less when the picture is up for under twice that. A slide
also moves in from (out to) beyond the top or bottom edge, whichever it sits nearer. Sizes and places in the px of a
frame `frame_h` high.

## overlay_pictures

The timeline editor's overlays as items for `_overlay_graph`. One whose picture can't be read is left out: as an
ffmpeg input it would fail the whole burn, captions included.

## _overlay_graph

The filter graph that lays each item's picture (inputs 1…) over input 0 for its time, then the captions.
Their places and sizes are in 1080-high px; `factor` is the video's height over that.

## logger

[NOTE] [Editor] This module previously had no logger at all — every ffmpeg
failure was either swallowed (DEVNULL) or surfaced as a bare exception
with no context. Matches the `setup_logger` convention used everywhere
else in this codebase.

## _STDERR_TAIL_BYTES

Cap on how much stderr tail we keep in memory/log per failure. Ffmpeg
verbose logs can run to megabytes; we only need the last chunk (where
the fatal error line lives) for diagnostics, not the entire stream.

## _REPLACE_RETRY_ATTEMPTS

Retry budget for the final os.replace() onto output_path — on Windows a
just-finished output file can be transiently held open by something with
no real stake in it (Explorer's thumbnail/preview handle, an antivirus
scan, a media player the user has the previous render open in) for a
few hundred ms right as this process tries to replace it, which raises
PermissionError (WinError 5) even though nothing is actually wrong with
the render itself. A short retry-with-backoff clears the transient case
instead of failing the whole render over someone else's file handle.

## filter_path

`path` for a single-quoted ffmpeg filter option ('...'): forward slashes, the drive colon escaped, and an
apostrophe (C:/Users/O'Brien) closed out of the quotes with three backslashes (tested: [ ] , ; are fine).

## sweep_stale_temp_files

Deletes ".<name>.<uuid>.tmp.<ext>" files left by killed renders. Files
touched within `min_age_seconds` are kept, since a live render may own them.

## _TIMESCALE

Every concat segment is written with this MP4 video time base, so the final
stream-copy join never mixes time bases (see concat_from_timeline).

## VideoExporter.__init__.self._temp_path

Every frame is written to a private temp file in the SAME
directory as output_path (same filesystem — required for the
os.replace() in release() to be an atomic rename rather than a
copy) instead of straight to output_path itself. output_path
is only ever touched once, at the very end of a SUCCESSFUL
release() — so a render that's killed mid-stream (e.g. the
app's cancel button, which SIGKILLs this whole process) leaves
only this throwaway temp file corrupted; whatever valid video
already existed at output_path before this render started is
never overwritten.

## VideoExporter.__init__.self.frames_written

Frames written so far: where in the clip (frames / fps seconds) the
next one lands, for timing that has to meet the narration.

## VideoExporter._make_temp_path

A private, collision-safe path in output_path's OWN directory
(not the OS temp dir — os.replace() in release() needs same-
filesystem to be atomic) to write into instead of output_path
directly. Leading "." hides it from a casual directory listing;
the uuid suffix means two concurrent renders into the same
directory (or a leftover temp file from a killed previous run)
can never collide on the same path.

## VideoExporter._open_ffmpeg_writer.(line 633: `return subprocess.Popen(`)

[FIXME] [Editor] stderr must stay PIPE'd and only ever be drained via
communicate() — a bare .wait() here deadlocks once ffmpeg fills the pipe buffer.

## VideoExporter._open_ffmpeg_writer.stderr

[NOTE] [Editor] was DEVNULL — now captured so failures are
diagnosable. Drained exclusively via communicate() (never
a bare .wait()) to avoid the pipe-full deadlock described
in the module docstring.

## VideoExporter.write.(line 659: `_, stderr_bytes = self.proc.communicate()`)

[NOTE] [Editor] ffmpeg died mid-stream. Previously this exception
would propagate bare (or, in FrameSink's variant, get
silently swallowed) with zero indication of *why* the
encoder process exited. `communicate()` here safely
drains any buffered stderr and reaps the process so we
can attach the real ffmpeg error message instead of
letting every subsequent frame re-raise the same
uninformative BrokenPipeError.

## VideoExporter.write.(line 671: `Path(self._temp_path).unlink(missing_ok=True)`)

Only the throwaway temp file was ever touched (see
__init__) — output_path itself is untouched, so there's
nothing to protect there; just clean up our own mess.

## VideoExporter._finish_ffmpeg_output.(line 694: `_, stderr_bytes = self.proc.communicate()`)

[NOTE] [Editor] communicate() instead of wait() — deadlock-safe stderr
drain, see module docstring.

## VideoExporter._finish_ffmpeg_output.(line 699: `if self.proc.returncode != 0:`)

[NOTE] [Editor] Actually check the exit code. This was previously
ignored entirely, so a failed encode looked identical to a
successful one to every caller downstream.

## VideoExporter._finish_ffmpeg_output.(line 718: `try:`)

The only moment output_path itself is ever touched — an
atomic rename (same directory/filesystem, see
_make_temp_path) onto the real destination, now that ffmpeg
has confirmed the encode actually finished. A process
killed at any point before this line leaves whatever was
already at output_path completely untouched.

## VideoExporter._finish_ffmpeg_output.(line 727: `Path(self._temp_path).unlink(missing_ok=True)`)

Every retry was denied (a persistent file lock outliving
the whole retry window) — clean up the fully-encoded
temp file before re-raising, same as the two error paths
above (broken pipe, nonzero exit) already do, so a
failure here doesn't leave an orphaned hidden
".name.<uuid>.tmp.mp4" behind in the output directory.

## VideoExporter._content_shift_filter

ffmpeg filter moving the picture down by `shift_1080` px of a 1080-line frame (up when negative), filling
the gap with the outro's background and cutting what leaves the frame. "" for no shift.

## VideoExporter._hold_extra_seconds

Seconds the last frame is held so the picture lasts as long as its sound.

The narration (plus its start delay) can outlast the video: the
picture would end while the voice is still speaking, and every clip
after it would drift against its sound. Hold the last frame until the
voice is done, and a little beyond (tuning.AUDIO_END_HOLD_SECONDS).
An editor timeline states each clip's length (as its preview plays it), used as is: no end_hold either,
or everything placed after it (the outro title) came out 1 s early (2026-10-23).
end_hold: extra seconds on the last frame (the goodbye before the outro, tuning.ENDING_HOLD_SECONDS).

## VideoExporter._fade_out_timing

(when the closing fade starts, its length): the video's last clip fades to black and silence.
The start is None when there is no fade.

## VideoExporter._segment_video_filters.filters

Every segment must have the same picture size: the concat step below
stream-copies, and a clip of another size (the 1280x704 intro/outro
cards among 1920x1080 clips) would break the joined video. A clip of
another size is scaled to fit and letterboxed.

## VideoExporter._segment_video_filters.blank

The Video lane is hidden in the editor: the clip stays (its length and sound are the video's) and its picture is painted black.
Overlays, titles and subtitles are burned in later, so they still show.

## VideoExporter._segment_video_filters.(line 931: `if target_fps:`)

...and the same frame rate: segments at 24/25/30 fps joined by stream
copy lose their timing (the video ended minutes before the audio).

## VideoExporter._segment_audio_args

The audio filter arguments of one segment (delay, volume, padding, fade, and the footage's sound mixed under).

The narration starts `audio_offset` seconds into the clip (a leg's
silent opening, see services/vdoprocessing/cliptiming.py), so the
voice begins with the walk instead of at the first frame. The audio
is then padded with silence up to the video's end (-shortest cuts at
the video): every segment's audio must last exactly as long as its
video, or each later clip's sound starts early in the joined video.

## VideoExporter._mux_track_for_concat

Combines one timeline track's silent video with its own separate
audio track (see timeline_step.legs_clips — video and audio are
kept as two independent tracks all the way through the pipeline so
a frontend NLE can edit them separately) into a single per-segment
file the final concat step below can stream-copy.

A track with no audio gets silence generated to match its video's
own length instead of being left as a bare video stream — the
concat demuxer's `-c copy` stream-copy requires every segment to
carry the SAME stream layout, so a mix of audio-bearing and
audio-less segments would fail or drop audio unpredictably once
concatenated. `-shortest` is only used for that silence case (an
`anullsrc` stream is infinite and must be capped to the video's own
length) — a REAL audio track is deliberately never trimmed to here
either, matching mux_audio_to_video's own reasoning: this project's
clips are already sized so their own narration fits inside their
own video length, so trimming would only ever cut video short.

## VideoExporter._mux_track_for_concat.(line 1080: `raise RuntimeError(`)

Fails the export: the clip without its sound (and a different stream layout) would leave it
silent and shift every later clip's sound, while the export still reported success.

## VideoExporter._timeline_size

The size the finished video has: the timeline's own resolution when
it states one, else the size most of its clips already have.

## VideoExporter._timeline_size.(line 1118: `try:`)

export_height (the Export dialog's 720p/1440p/4K): that height at the clips' own aspect ratio.
x264 with yuv420p needs even sizes, so an odd result is rounded up to the next even number.

## VideoExporter._crossfade_pair

Joins two muxed segments with a crossfade of `seconds` (the first
one dissolves into the second) as ONE re-encoded segment, sized and
timed like the first. Used between two legs joined at a return stop,
into the outro, and wherever the editor sets a fade. Returns None if it
can't be done (the caller then cuts as before).

## VideoExporter._crossfade_pair.d

The dissolve runs on EXTRA frames: the first clip's last frame is held
for `d` more seconds inside the dissolve only, so there is no visible
freeze before it. Never longer than half the second clip.

## VideoExporter._check_clips_exist

[NOTE] [Editor] The strict pre-flight check, run BEFORE opening any files —
catching a missing clip early gives a clear error instead of a
partially-built concat manifest pointing at a file that doesn't exist.

## VideoExporter._join_crossfades

The segments with every track marked fade_into_next_seconds (see timeline_step)
dissolved into the track after it: the pair becomes one segment.

## VideoExporter.concat_from_timeline

NLE Engine: Stitches atomic clips using strict absolute paths and pre-flight file checks.

Every clip the pipeline produces stays silent, with its narration
kept as a separate track in timeline_data (see runner.py) so a
frontend editor can edit video and audio independently — this is
the ONE place they're finally combined, muxing each track's own
audio onto its video (see _mux_track_for_concat) right before
concatenating, rather than baking audio into clips earlier in the
pipeline where it could no longer be edited separately.

## VideoExporter.concat_from_timeline.tmp_dir

Beside the output, not in the system temp folder: the music/subtitle passes are renamed onto the
output, and Windows refuses a rename from C:'s temp folder to a project on another drive.

## VideoExporter.concat_from_timeline.partial

Built beside the export and swapped in at the very end: a failed or cancelled export keeps the last
good video (the temp folder can be on another drive, where os.replace can't move it).

## VideoExporter.concat_from_timeline.report

Percent of the export each step takes, from a timed real export (clips ~25%,
crossfades ~22%, music ~1%, subtitle burn ~50%), so the bar moves at an even pace.

## VideoExporter._mix_unlinked_audio

The editor's audio ("sounds": path, start, trimIn, length, volume, speed, role), or a render's own
free narration ("unlinked_audio"), each mixed in at its own timeline time over the joined video.
The joined video's sound is padded first (`aresample=async=1:first_pts=0`): joining clips leaves small gaps
that made every later sound early or late by up to 0.12 s (measured on a real project, 2026-12-24; now 0).
60 at a time (`_MIX_AT_ONCE`): Windows takes about 32,000 characters in one command.
A file that can't be read is left out with a warning, and the others are still mixed.

## VideoExporter._songs

`music` in timeline.json: a list of {path, start, trimIn, length?, volume, duck?}. Without `length` a song plays
until the video ends. Older files have one object with `parts` of their own volume: each part becomes a song.

## VideoExporter._mix_songs

All songs in one command, each repeated to its length and put at its time, then dipped together under the
sound that is there. shortcut: not in batches like `_mix_unlinked_audio`; hundreds of songs could pass Windows' command length.

## VideoExporter.burn_subtitles

NLE Engine: Burns an .srt or .ass subtitle file permanently into a video track (Cross-Platform Safe).
`pictures`: text items drawn as their picture (split_card_texts), laid over under the captions.
`logo`: the project's logo (see logo_overlay), laid over everything; no subtitle file is needed then.

## VideoExporter.burn_subtitles.keep_filters

The joined clips differ in their colour tags, and ffmpeg restarts its filters at each change: a card's
one-frame picture (or the logo) is then gone for the rest of the video.

## VideoExporter.upscale_video

Scales a clip up to target_width x target_height via ffmpeg's CPU
lanczos filter (no GPU/VRAM cost — unlike ComfyUI's own upscaler,
this doesn't compete with attraction-video generation for the 8GB
VRAM budget). Used to bring ComfyUI attraction clips (rendered at a
lower resolution to fit VRAM) up to match the 1920x1080 map/waypoint
clips before they're combined, since nothing else in the pipeline
reconciles mismatched clip resolutions.

## VideoExporter.upscale_video.video_path

[NOTE] [Editor] CPU lanczos scale keeps this off the GPU so it doesn't
contend with ComfyUI's attraction-video generation for the 8GB VRAM budget.

## VideoExporter.burn_static_label

Burns a single always-on text label (e.g. an attraction clip's
place name) into a video for its entire duration. Reuses the same
subtitles-filter approach as burn_subtitles/introclip's title card —
one big single-cue .srt spanning the whole clip instead of many
timed lines — rather than introducing a second burn-in mechanism.

## VideoExporter._finalize_filters.(line 1754: `vf_parts.append("unsharp=5:5:0.5:5:5:0.0")`)

Mild luma-only unsharp mask — just enough to counter a
lanczos upscale's softening, not a stylistic sharpen.

## VideoExporter.finalize_clip

Fuses duration-fit + upscale + label burn into one ffmpeg pass.

`denoise`: an ffmpeg filter run first, at the clip's own size (tuning.ATTRACTION_DENOISE).

Combines what used to be up to three sequential ffmpeg re-encodes
— trim_video_duration, upscale_video, and burn_static_label, each a
full decode+encode pass over the same clip — into a single filter
graph and a single encode. Pass only the stages actually needed;
omitting all of them is just a (still single-pass) re-encode/copy.

trim_to and hold_to are mutually exclusive: trim_to hard-cuts the
tail (same as trim_video_duration); hold_to plays the clip at its
natural speed and then freezes/clones the final frame (ffmpeg's
tpad) to pad out the remaining gap — motion stays at normal speed,
only the padding is static. There's deliberately no time-scaling
(setpts) option here — stretching the WHOLE clip in slow motion
would visibly exaggerate any motion instability in a generated
clip, so an overlong/underlong clip is always trimmed or
freeze-held, never sped up or slowed down. scale_to applies a
lanczos resize; sharpen adds a mild unsharp pass right after it to
claw back some of the perceived softness a lanczos upscale
introduces. label_text burns a full-duration top-left caption (see
burn_static_label) using the SAME output duration as trim_to/
hold_to, so the label's .srt cue doesn't have to be probed against
a not-yet-written file.

## overlay_pictures

A card overlay becomes one clip (`card_clip.card_clip`, cached in `.card_clips` beside the card file). The cache key holds each state
picture's mtime and size, because `redraw_cards` keeps the file names. A card file that is malformed (empty trace, no states) skips
that card with a warning instead of stopping the export.
