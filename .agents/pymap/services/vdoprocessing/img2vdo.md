# services/vdoprocessing/img2vdo.py

Notes moved out of `services/vdoprocessing/img2vdo.py`, by the name they explain (first line numbers as of the move).

## module

Image-to-Video Service for Attractions
----------------------------------------------------------------------------
Handles image-to-video generation (ComfyUI/Wan2.2, falling back to local
AI-outpaint + pan on failure), multi-image list detection, concatenation
via VideoEditor, and audio synchronization.
----------------------------------------------------------------------------

## _ClipPlan

What one stop's clip is built from.

The stop's own footage comes first, then its photos; `sources`, `is_video`, `prompts`, `pans` and `keys`
run in parallel over both.

## AttractionVideoGenerator._TARGET_WIDTH

[NOTE] [Config] Matches mapfetcher.py's MapFetcher.fetch_image/process_residential_sequence
default output_size — the resolution the map/waypoint clips actually
render at. ComfyUI attraction clips are generated smaller (currently
1280x704) to fit the 8GB VRAM budget; upscaling here keeps every clip
the same resolution before subtitle burning, since nothing downstream
in the pipeline reconciles mismatched clip sizes.

## AttractionVideoGenerator._AUDIO_DURATION_TOLERANCE_SECONDS

[NOTE] [Editor] Audio/video duration mismatch tolerance. Multi-image waypoints
concatenate several fixed-length ComfyUI clips together (e.g. 2 x 7s
= 14s), which can run far past a short narration — left uncorrected,
that mismatch reaches the downstream timeline/NLE step, which pads
the gap by freezing on the last frame until the narration ends.
Single-image waypoints get the same general tolerance; multi-image
ones get a tighter overshoot cap since concatenation compounds error.

## AttractionVideoGenerator._EXACT_FIT_SLACK_SECONDS

How close to its narration an attraction clip must end: closer than a
frame or so is left alone, anything more is trimmed or filled.

## AttractionVideoGenerator._MAX_GENERATED_CLIP_SECONDS

Caps how long a single generated clip is actually asked to run for
(the `duration_sec` passed to _generate_single_clip), regardless of
narration length. ComfyUI/Wan2.2 already self-limits to roughly this
range via tuning.COMFYUI_MAX_FRAMES, but the local pan/zoom fallback
(local_pan_generator.py) has no such cap of its own — it renders
exactly `duration_sec` worth of frames, so an 18s narration on one
image used to generate an 18s clip outright (slow, and no longer
trimmed back down now that duration-fitting is disabled — see
_DURATION_FIT_ENABLED). Applied uniformly to both generators so
neither one is a surprise outlier.

## AttractionVideoGenerator._MAX_EXTENDED_CLIP_SECONDS

ComfyUI's own ceiling once sequential extension is on: up to
tuning.COMFYUI_EXTEND_MAX_SEGMENTS chained segments (see
comfyui_i2v_client._resolve_segments) - or no ceiling at all when that's
None (chains to the whole narration; the user's choice). The 5s cap
above then applies only to the local pan/zoom fallback it was written
for.
Shots/parallax fill any length themselves (parallax is cheap, on the CPU).

## AttractionVideoGenerator._MAX_HOLD_SECONDS

No cap on how long _resolve_duration_fit will freeze-hold a clip's
last frame to cover an undershoot — the attraction clip must stay on
screen for the full narration rather than cutting away mid-sentence,
even when that means a long static hold (ComfyUI tops out around
~5s, so narration routinely outlasts the generated motion by a lot).

## AttractionVideoGenerator._PENDING_SUBDIR

Multi-image waypoints (2+ popup images -> 2+ generated clips) are no
longer auto-combined here — combining is deferred until the frontend
explicitly approves it (via finalize_pending_video), so a user gets a
chance to review the individual clips first. Raw clip paths + the
info needed to finish the job are parked here as a small manifest.

## AttractionVideoGenerator._INPUTS_SUBDIR

Which photo clips (by _clip_key) a deliverable was built from, so an
added/changed photo or preset rebuilds it. Older records hold "pans".

## AttractionVideoGenerator.photo_shares

Seconds each photo stays on: from one {next} cue (`cuts`, seconds into the narration) to the next; None
(an equal split) without a usable cut per photo after the first.

## AttractionVideoGenerator._write_inputs

`requested`: seconds each photo clip (by key) was generated for;
`target`: the narration length the deliverable was fitted to; `cuts`: its {next} cues.

## AttractionVideoGenerator._clear_stale_outputs

[NOTE] [IO] Called at the start of a fresh generate for a waypoint (the
user re-running it). Removes anything a previous run left behind for
the same output_filename — the finalized deliverable itself, and any
pending manifest + its now-superseded raw clips — so regenerating
doesn't silently leak old files that nothing else will ever clean up.

## AttractionVideoGenerator._clear_stale_outputs.manifest_path

The old deliverable stays until the new one replaces it (_partial_path):
a cancelled rebuild used to leave the waypoint with no clip at all.

## AttractionVideoGenerator._partial_path

Where `path` is written until it's complete, then os.replace'd over
the old one - a cancel never leaves a missing or half-written file.

## AttractionVideoGenerator._generate_single_clip

[NOTE] [Animation] Generates a single video clip from an image and prompt.

Default path: the bundled ComfyUI server running Wan2.2-TI2V-5B-Turbo
(GGUF, Q6_K quant) — see comfyui_i2v_client.py. Earlier LTX-2 attempts
at the step counts/quantization an 8GB card forces were unreliable
(near-static output unless heavily prompted, prone to "melting" over
longer clips); Wan2.2's turbo checkpoint at 4 steps doesn't have that
problem. If the ComfyUI server can't be reached or a generation fails
for any reason, falls back to the local AI-outpaint + deterministic
pan/zoom generator (local_pan_generator.py) so a waypoint never
hard-fails just because the local GPU service had a bad run. See
services/model/ for the exploration that led to the local fallback.

## AttractionVideoGenerator._generate_single_clip

_generate_single_clip_here, in its own process (ATTRACTION_CLIP_IN_CHILD)
so the photo's RAM is all handed back when it's done; in this process if
the child can't run.

## AttractionVideoGenerator._generate_single_clip_here

Generates a clip via ComfyUI (Wan2.2 I2V), falling back to the
local pan/zoom generator on failure. Returns the raw clip path.

`save_path` lets the caller give this clip a deterministic name
(rather than the old random-uuid one) so a checkpointed rerun can
recognize and reuse it later — see the per-image loop in
process_attraction_video.

## AttractionVideoGenerator._generate_single_clip_here.(line 338: `return clips.render(clips.Request(`)

Which effect makes it, in order: services/vdoprocessing/clips/. The project setting "AI photo clips" off is
`wants_cpu`: the 3D photo on the CPU, unless this photo was ticked for AI.

## AttractionVideoGenerator._cpu_only

settings.photo_clip_engine "cpu": no ComfyUI, the 3D photo move for every preset.
`ai`: this one photo's own choice (waypoint.imageAi), which wins - with the setting off the editor picks
the few photos worth ComfyUI one by one, every other photo staying on the CPU.

## AttractionVideoGenerator._DURATION_FIT_ENABLED

[NOTE] [Editor] Decides whether a generated clip needs trimming (runs
too long past the narration) or holding (runs too short) to land
within `overshoot_tolerance` of target_audio_duration. Returns
(trim_to, hold_to) — at most one is non-None; both None means the
clip is already close enough to use as-is.

Undershoot is handled by freezing the last frame for the gap (hold_to)
rather than slow-motion PTS-stretching the whole clip — ComfyUI/Wan is
hard-capped at tuning.COMFYUI_MAX_FRAMES (~5s at COMFYUI_FPS), while
real narration routinely runs 15-30s, so a naive stretch here would
play the clip at roughly a fifth speed. That doesn't just look slow —
a generated clip's motion is already only approximately stable (fast/
turbo low-step diffusion), and stretching it 3-6x turns any small
per-frame drift into obvious, ugly wobble. Holding the last frame
keeps the actual generated motion at its native, correct speed and
only pads with a static frame, which is unnoticeable by comparison.
Narration-based fitting is enabled: a clip that overshoots is trimmed
to target_audio_duration, and a clip that undershoots is held on its
last frame for the full gap (no cap — see _MAX_HOLD_SECONDS above) so
the attraction clip never cuts away before its narration finishes.

## AttractionVideoGenerator._resolve_duration_fit.(line 390: `if generation_cap and current_duration > self._MAX`)

Flat hard cap, independent of narration length — trim only, no
hold/stretch, regardless of _DURATION_FIT_ENABLED below. Only for a
clip straight out of a generator: one already extended by the slow
move or combined from several photos is meant to be long.

## AttractionVideoGenerator._resolve_duration_fit.overshoot

Exact fit: an attraction clip lasts exactly as long as its
narration. A gap inside `overshoot_tolerance` used to be left for
the export to freeze (a visible freeze at the end), so any gap or
overrun past _EXACT_FIT_SLACK_SECONDS is now fitted here instead.

## AttractionVideoGenerator._fit_and_finalize

[NOTE] [Editor] Shared tail end of clip processing: fit duration, place at the
project's output path, and upscale. Used by both the single-image path
in process_attraction_video and finalize_pending_video's multi-image
path, so the two stay in sync instead of drifting apart.

## AttractionVideoGenerator._fit_and_finalize

`generated_pan`: a generated clip's preset, which gets the denoise
finish (None for user footage and an already finished clip).

Trims/stretches video_path to within tolerance of
target_audio_duration, upscales it, and (if place_label is given)
burns it into the top-left corner — all in a single ffmpeg pass via
VideoExporter.finalize_clip, falling back to the old three-pass
per-stage pipeline only if that fused pass itself fails outright
(kept as a safety net; each stage there can fail independently
without losing the whole clip). Narration audio is intentionally
NOT muxed in here — see process_attraction_video's docstring for
why.

## AttractionVideoGenerator._fit_and_finalize.pan

A still photo ("none") is simply held to the narration length - the
raw-clip cap is for generated motion, and made a still stop at ~8s.

## AttractionVideoGenerator._fit_and_finalize.(line 473: `from services.vdoprocessing.place_label import rec`)

[NOTE] [Editor] Duration-fit + upscale + label burn used to be three
sequential ffmpeg re-encodes (trim/adjust, then a separate upscale
pass, then a separate label-burn pass) — three full decode/encode
passes over the same clip. finalize_clip fuses whichever of those
are actually needed into one filter graph and one encode.
The place name goes on the editor's text track instead of into the pixels.

## AttractionVideoGenerator._extend_short_clip

(clip, trim_to, hold_to) after ending the clip on its photo, or letting a moving preset
keep moving where its clip falls short, instead of freezing the last frame.

A moving preset whose Wan clip falls short (the segment cap) keeps
moving via slow_move.py instead of freezing; see _fill_with_slow_move.

## AttractionVideoGenerator._fit_and_finalize_stagewise

[Core] Slow-path fallback for _fit_and_finalize: the original
three-separate-ffmpeg-passes implementation, kept so a fused-pass
failure (e.g. an unusual filter-graph edge case) degrades to something
slower rather than losing the clip — each stage here fails
independently (a label or upscale problem doesn't sink the clip).

## AttractionVideoGenerator._fit_stage.(line 595: `if temp_fitted_video:`)

temp_trimmed_*/temp_scaled_* was copied from, not moved —
without this it's left behind on disk permanently every time
this fallback path runs.

## AttractionVideoGenerator.finalize_pending_video

[NOTE] [Animation] Combines previously-generated attraction clips into
one waypoint video, once the frontend has reviewed and approved them.

## AttractionVideoGenerator.finalize_pending_video

Call this once the frontend confirms it's okay to combine a
waypoint's clips (the ones process_attraction_video parked in a
pending-manifest instead of auto-combining). Mirrors the tail end
of process_attraction_video, starting from already-rendered clips
instead of generating new ones. Narration audio is still not muxed
in here — same deferral as process_attraction_video.

## AttractionVideoGenerator.finalize_pending_video.(line 684: `if temp_combined_video:`)

temp_concat_* was only ever an intermediate input to
_fit_and_finalize, never cleaned up afterward — leaked to disk
on every multi-clip finalize otherwise.

## AttractionVideoGenerator._fill_with_slow_move

Whether a moving clip `gap` seconds short of its narration gets
slow_move's tail rather than a last-frame hold: only a real shortfall
(over 1s), and only when the Wan chain may stop short (capped, or
chain-to-full-length off).

## AttractionVideoGenerator._end_on_photo

With the "photo" tail: the whole animation, then the original photo
until `target`. None when it doesn't apply, or when the animation
alone reaches `target` (the plain fit then cuts it there).

## AttractionVideoGenerator._fit_clip_to_share

One photo's clip made exactly `share` seconds long: trimmed if
longer; if shorter, continued with the slow move for a moving preset,
or held still for "none". Returns the path to use (clip_path itself
when it already fits).

## AttractionVideoGenerator._concat_reencoded

Joins clips in order, re-encoded at one size/fps: the pieces come
from different encoders (Wan, still photo, slow-move tail), which a
stream-copy join can glitch on. At the final size, so 1920x1080
shot/parallax clips aren't shrunk and blown back up.

## AttractionVideoGenerator._fit_to_shares

Each clip fitted to its share of the narration (the clip itself when there is no narration yet);
the files made on the way are added to `temps` for the caller to delete.

## AttractionVideoGenerator._combine_clips

A multi-photo waypoint's clips as one deliverable: each fitted to
its share of the narration (`shares`, from {next} cues, else equal; _fit_clip_to_share),
joined in order, then finalized like a single clip.

## AttractionVideoGenerator._clip_plan

What the stop's clip is built from: its own footage first, then its photos, each with a prompt,
camera preset and cache key.

## AttractionVideoGenerator._clip_plan.video_list

The stop's own footage takes the place of its first photos (1 video + 3 photos = the footage, then photos
2 and 3) and plays first; the rest of the clip is built from the photos that are left.

## AttractionVideoGenerator._clip_plan.cpu_of

A CPU-only clip is another clip than the AI one: switching the setting (or one photo's own tick) makes
that photo's move again, and only that one.

## AttractionVideoGenerator._clip_plan.plan.sources

Footage is one more clip of the same stop: the same share split, one fit and one label for the whole
thing. Keyed by the file itself, so it is only normalised once.

## AttractionVideoGenerator._raw_clip_for

The raw clip of source `idx`: the kept one when it still covers its share, else a new render.
None when the render failed. `requested_by_key` records the length asked for a new render.

## AttractionVideoGenerator._render_raw_clips.default_clip_seconds

Split the target narration duration evenly across multiple images
in one waypoint (so the concatenated result lands near the target
instead of badly overshooting); fall back to a reasonable default
when there's no narration yet to size against.
No narration: one normal Wan generation per photo (a single
COMFYUI_MAX_FRAMES segment, ~3.7s), no extension.

## AttractionVideoGenerator._assemble_deliverable

Several clips are combined in order, each photo taking its share of the narration, so the whole clip
lasts as long as the narration; a single one is fitted, placed at output_filename and upscaled.

(It used to be parked for an approval step nothing in the app ever triggers, so these waypoints had no
attraction video at all.) Narration audio is NOT muxed in here — see process_attraction_video.

## AttractionVideoGenerator.process_attraction_video

`photo_cuts`: seconds into the narration where photo 2, 3, … come in (the script's {next} cues); unset or
not one per photo: an equal split.
`videos`/`video_sound`: the stop's own footage, played before its photos as one more clip of the same stop.
Main processor:
1. Checks if popup_image is a list or single string.
2. Generates clips for all images using paired prompts.
3. Single image: fits duration, upscales, returns the finished
   (audio-less) clip. Multi-image: does NOT auto-combine — writes a
   pending manifest and returns None; call finalize_pending_video()
   once the frontend approves combining the clips.
4. Narration audio is deliberately NOT muxed in — subtitles still
   get burned onto whatever's returned via the normal pipeline
   subtitle step, but audio muxing is a separate, later step so a
   human gets a chance to review the clip(s) first.

Checkpointing (skipped entirely when `force` is True):
- If the final deliverable already exists, returns it immediately.
- If a pending manifest already exists and every clip it lists is
  still present, leaves it alone (still awaiting finalize) instead
  of regenerating.
- The deliverable is rebuilt when its photos or presets change.
- Each photo's raw clip is kept as raw_<output stem>_<_clip_key>.mp4
  (photo content + preset) and reused while it's long enough for its
  share — adding a photo only generates the new one; the others are
  trimmed to their new share.

## AttractionVideoGenerator._fits_narration

The deliverable was fitted to this narration length (the recorded
one, else its own length for a clip made before it was recorded).

## AttractionVideoGenerator._refit_deliverable

No kept photo clips to rebuild from: the finished clip itself is
trimmed or extended to the new narration.

## AttractionVideoGenerator._raw_clip_covers

A kept photo clip is reusable if it was generated for at least its
current share (made for a shorter one, Wan would stop moving early),
or always unless ATTRACTION_REGENERATE_FOR_LONGER_NARRATION: the fit
step trims it or fills the rest on the CPU. Unknown request length
(older clips): reuse.

## AttractionVideoGenerator._migrate_index_named_raws

Renames raw_<stem>_<idx>.mp4 clips from before content keys, when
the recorded presets show they were made for the same photos.

## AttractionVideoGenerator._adopt_raws_by_key

Copies in a clip made under another name with the same content key
(photo + preset): renaming a stop (猿坂峠 -> 三輪神社, 2026-10-07) used to
re-render every photo it had.

## AttractionVideoGenerator._lock_signs

Pastes the photo's real signs over the generated ones, once per raw
clip (a .signlock marker beside it; reused clips get it on their next
build). Still clips are the photo itself and are skipped.
