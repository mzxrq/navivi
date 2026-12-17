# services/vdoprocessing/vdoeditor.py

Notes moved out of `services/vdoprocessing/vdoeditor.py`, by the name they explain (first line numbers as of the move).

## module

Video Editor Service (vdoeditor.py)
---------------------------------------------------------------------------
Handles the concatenation and merging of video and audio files using FFmpeg.
Integrates with the JobConfigManager to automatically route outputs to the
correct centralized assets directories.
---------------------------------------------------------------------------

## ConcatListManager.create_manifest

Creates a temporary text file listing the inputs for FFmpeg's concat demuxer.
Format requires: file 'absolute/path/to/file.mp4'

## VideoEditor._resolve_output_path

Dynamically routes outputs to the project's assets directory,
e.g. <directory_path>/assets/video — every generated output
(audio/video/subtitles) lives grouped under assets/, alongside the
project's raw input assets (popup images).

## VideoEditor.concatenate_media

Concatenates multiple media files (audio or video) sequentially.
Note: Files must share the same codecs, resolutions, and framerates
for a safe stream copy.

## VideoEditor.mux_audio_to_video

Merges an audio track into a video segment, pinning sample rates
and channels to prevent pitch-shifting or desync issues.

## VideoEditor.mux_audio_to_video.(line 239: `str(output_path),`)

[NOTE] [Editor] Deliberately no -shortest: it would cut the VIDEO to a shorter narration (the overview
clip is paced off the route, not the narration). A narration longer than the video is handled upstream
by sizing the render to cover it (render_step.py's overview_audio_duration).

## VideoEditor._probe_audio_format.probe_cmd

[HACK] [Editor] Pin -ar/-ac to the source: left alone, ffmpeg's AAC encoder can pick another rate or
layout and the audio plays back pitch-shifted ("chipmunk").

## VideoEditor.trim_video_duration

Cuts a video's tail off so it lasts exactly target_duration, at
normal playback speed (no PTS/speed scaling). Used when a clip runs
longer than its narration audio by more than the allowed tolerance —
trimming here keeps duration mismatches from reaching later
pipeline/timeline steps, which would otherwise pad the gap with a
frozen last frame.

## VideoEditor.trim_video_duration.(line 312: `"-c:v",`)

Re-encoded rather than "-c copy": a stream copy can only cut
at keyframe boundaries, and these short (~7s) generated clips
may have only one keyframe at the very start — a copy-trim
would then not actually shorten the file at all.

## VideoEditor.hold_last_frame

Extends a video to target_duration by holding its last frame,
rather than slow-motion PTS-stretching the whole clip (see
adjust_video_duration) — for a clip whose actual motion is only
approximately stable (e.g. fast/turbo-step AI generation), stretch
exaggerates any per-frame drift into obvious wobble, while holding
a still frame is unnoticeable padding. No-ops (a straight copy) if
the clip is already at or past target_duration.
