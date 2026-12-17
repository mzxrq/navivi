# services/vdoprocessing/comfyui_i2v_client.py

Notes moved out of `services/vdoprocessing/comfyui_i2v_client.py`, by the name they explain (first line numbers as of the move).

## module

ComfyUI-backed image-to-video client for attraction clips
(Wan2.2 GGUF: TI2V-5B-Turbo or the I2V-A14B pair - see tuning.COMFYUI_MODEL).

Talks to the bundled ComfyUI install at src-python/bin/ComfyUI over its
REST API (submit a workflow graph, poll for completion, download the
result) — same "auto-start a local server on first use" shape as
services/tts/ttsengine.py's IrodoriTTSClient, reusing its generic
idle_watchdog.py rather than duplicating it.

This is the feature that replaced local_pan_generator.py as the default
attraction-clip generator (see img2vdo.py's _generate_single_clip) — that
module remains as the automatic fallback if ComfyUI can't be reached or a
generation fails.

## _ServerLogReporter

Turns ComfyUI log lines into the CLI status line (progress/phase) and
persistent notes (warnings, errors, tracebacks).

## _WORKFLOW_TEMPLATE

API-format graph (class_type + inputs, keyed by node id) captured from the
official "Wan 2.2 5B Video Generation" ComfyUI template
(video_wan2_2_5B_ti2v) with its UNETLoader swapped for ComfyUI-GGUF's
UnetLoaderGGUF pointed at the Q6_K quant — see comfy_wan_test exploration.
Values marked below are overwritten per-call; everything else (wiring,
node types) must not change without re-deriving from a working template —
see the comfy skill's "never hand-edit a workflow" rule.

## line 206: `"8": {`

Tiled, not plain VAEDecode: decoding all frames at full size in one
pass needs more VRAM than an 8 GB card has left with the Wan model still
loaded, spills into system RAM and takes 10+ minutes per clip; in
tiles/frame chunks it fits (see tuning.COMFYUI_VAE_TILE_*).

## _a14b_template

Wiring from ComfyUI's "Wan 2.2 14B I2V" template (video_wan2_2_14B_i2v)
with its 4-step Lightx2v path on: the high-noise expert samples steps
0..COMFYUI_A14B_SPLIT_STEP and hands its noisy latent to the low-noise
one. UNETLoader swapped for UnetLoaderGGUF, VAEDecode for the tiled one.

## _fun_camera_template

Wiring from ComfyUI's "Wan2.1 Fun Camera 1.3B" template
(video_wan2.1_fun_camera_v1.1_1.3B): WanCameraEmbedding turns the preset
into a camera path, WanCameraImageToVideo conditions on it plus a
CLIP-vision encoding of the photo. VAEDecode swapped for the tiled one.

## _resolve_frame_length

Wan wants a frame count of the form 4k+1. Rounds duration*fps to the
nearest such value, clamped to a sane range.

## _resolve_segments

(segment count, frames per segment) for a clip of duration_sec. One
segment sized to the duration when it fits in COMFYUI_MAX_FRAMES;
otherwise full-length segments, as many as the duration needs - capped at
tuning.COMFYUI_EXTEND_MAX_SEGMENTS, or uncapped (chains the whole
narration) when that's None.

## _resolve_motion_prompt

camera_pans entries (attraction_step.py) are short keywords
(panright/panleft/zoomin/zoomout/none) shared with
local_pan_generator.py's _CAMERA_PAN_PRESETS — not descriptive prose.
Anything not in that vocabulary (e.g. a waypoint label used as a
fallback prompt) is treated as a scene description and given a generic
motion suffix instead.

## _edge_cropped

image_path with tuning.COMFYUI_INPUT_EDGE_CROP trimmed off every edge,
as output_png; image_path itself when there's nothing to trim.

## _write_last_frame

Writes the LAST frame of video_path to output_png, its colours pulled
back to photo_path first (tuning.COMFYUI_CHAIN_COLOR_MATCH) so the next
segment starts from the photo own grade instead of inheriting the grading
Wan added - which is what makes the drift compound.

## _join_segments

Joins the chained segments into output_path at COMFYUI_FPS (frames
repeated when Wan generated at a lower COMFYUI_GEN_FPS). Every segment
after the first opens on a re-render of the frame it started from - the
segment before it already ended on that frame - so its first frame is
dropped.

## ComfyUII2VClient

Handles communication with the bundled local ComfyUI server for
attraction image-to-video generation.

## ComfyUII2VClient._PIDFILE

Written with the spawning process's PID right after Popen — see
IrodoriTTSClient's identical mechanism in services/tts/ttsengine.py.

## ComfyUII2VClient._server_process

One server subprocess is enough for every client instance/caller in
this process, same reasoning as IrodoriTTSClient.

## ComfyUII2VClient._other_process_is_starting_server

True if another live process is starting the server. A live PID is believed only when its command line is ComfyUI's:
Windows reuses PIDs and a crash leaves the pidfile behind, so a PID that is some other program now is a stale file (removed).
An unreadable command line is trusted, since a second copy next to a healthy one is the worse mistake.

## ComfyUII2VClient._ensure_server_running

Starts the bundled ComfyUI server as a subprocess if it isn't
already reachable, then waits for it to come up. Raises
RuntimeError if it can't be found/started or never becomes healthy
in time — callers should catch this and fall back to
local_pan_generator rather than hard-failing a waypoint.

## ComfyUII2VClient._spawn_server.popen_kwargs["creationflags"]

[NOTE] [ComfyUI] CREATE_NO_WINDOW, not DETACHED_PROCESS: with no console at all, numpy/scipy's
Fortran/MKL libs abort ("forrtl: error (200)"); this keeps a hidden console.

## ComfyUII2VClient.stop_server

Explicitly terminates the ComfyUI server now, rather than
waiting on its idle timeout — mirrors IrodoriTTSClient.stop_server.

## ComfyUII2VClient.clear_queue

Interrupts whatever ComfyUI is currently running and clears its
pending queue. Without this, a killed/restarted pipeline run leaves
its in-flight job running server-side — the next run's job just
gets queued behind it (and every restart after that queues another
one), so a slow/stuck generation only ever gets slower across
restarts instead of actually starting fresh. Best-effort: a
freshly-started server with nothing queued yet is a no-op here.

## ComfyUII2VClient._upload_image

Uploads a local image into ComfyUI's input directory so a
LoadImage node can reference it by name. Returns the server-side
filename (ComfyUI de-dupes/renames on collision).

## ComfyUII2VClient._build_graph

The template graph, filled in. With segments > 1 it is extended in
place (sequential extension, unrolled): each extra segment takes the
previous segment's decoded LAST frame as its start image, samples and
decodes `length` more frames, drops its own first frame (a copy of
that start frame), and all segments are batched together before
CreateVideo - one graph, so the model stays loaded throughout.

## ComfyUII2VClient._retry_after_transport_error.(line 938: `logger.warning(`)

[NOTE] [ComfyUI] A stale pooled keep-alive connection can drop mid-generation (seen as a WinError 10054
~10 min in) and httpx doesn't retry read failures on it; giving up would throw away the finished GPU work
and fall back to the slow local generator. Retrying on a fresh connection keeps waiting on the SAME
prompt_id, since ComfyUI keeps running server-side.

## ComfyUII2VClient.run_image_graph

Uploads image_path, runs build_graph(uploaded_name) and saves the
first image output_node produced to output_path. Raises on failure.

## ComfyUII2VClient.free_memory

Unloads every model ComfyUI holds, so the next job starts with
an empty GPU. Best-effort.

## ComfyUII2VClient.generate_clip

Generates one attraction clip via the bundled ComfyUI server
(Wan2.2 image-to-video, tuning.COMFYUI_MODEL) and saves it to
output_path. Raises on any failure (server unreachable, execution
error, timeout) — callers should catch and fall back to
local_pan_generator.generate_local_clip.

## ComfyUII2VClient._run_segment.videos

SaveVideo reports its output under "videos" on some ComfyUI
versions and "images" (with animated=[true]) on others — check
all the shapes actually seen rather than assuming one.

## ComfyUII2VClient._generate_chained

Last-frame chaining: one ComfyUI job per segment, each started from
a PNG of the previous segment last frame (colour-matched back to the
photo first), the segments then joined with ffmpeg. See
tuning.COMFYUI_CHAIN_LAST_FRAME for why this is the default over
unrolling every segment into one graph.
