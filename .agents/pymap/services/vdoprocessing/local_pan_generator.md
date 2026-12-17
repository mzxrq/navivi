# services/vdoprocessing/local_pan_generator.py

Notes moved out of `services/vdoprocessing/local_pan_generator.py`, by the name they explain (first line numbers as of the move).

## module

SDXL inpainting + BLIP captioning, loaded once and shared: jump_cut.py's AI outpaint uses them and
ltx_keyframed.py releases them between stages. The old outpaint-and-pan clip generator that lived here
was replaced by the ComfyUI / parallax / still-clip paths (img2vdo.py).

## _cuda_available

False when there is no GPU or no PyTorch at all.

[NOTE] [Animation] torch, diffusers and transformers are imported only where the AI outpaint needs them: the installed app's
Python has none of them (several GB), and the plain pan over the original photo, which is the fallback, must still work.

## _pipe

[HACK] [Animation] Loaded once and reused across every waypoint in a batch, instead of a fresh
from_pretrained() + del per call. Reloading per waypoint (the original
design) turned out to both balloon system RAM over a run — accelerate's
enable_model_cpu_offload() hooks leave reference cycles that `del` +
empty_cache() don't fully release, so each reload leaked on top of the
last — and made later waypoints dramatically slower (one call went from
~20s to ~8 minutes partway through a 15-waypoint run), consistent with the
CUDA/CPU allocators fighting fragmentation from the repeated churn. A
single long-lived pipeline avoids both.

## _cap_memory_fraction

Caps PyTorch's own CUDA allocator once per process so it raises a
clean, catchable torch.cuda.OutOfMemoryError instead of the point where
Windows' WDDM driver would otherwise silently spill into slow/unstable
shared system memory — cheap insurance against a repeat of the VRAM-
linked instability seen during earlier exploration.

## _get_pipe.(line 83: `if torch.cuda.is_available():`)

enable_model_cpu_offload() shuttles modules between CPU and GPU
VRAM as each is needed — meaningless (and raises "requires
accelerator, but not found") with no CUDA device to offload TO.
Observed in the wild: ComfyUI's own subprocess had a rough run
(a stalled/reset connection — see comfyui_i2v_client.py's
_wait_for_result) right before this fallback kicked in, and by
the time it did, torch.cuda.is_available() came back False here —
this used to hard-fail the outpaint step outright (silently
degrading to a plain, non-outpainted pan) instead of just running
the pipeline directly on whatever device is actually available.

## _describe_scene

One-shot BLIP captioning so the outpaint prompt is grounded in
whatever is actually in THIS photo, not a hand-written/stale prompt.
