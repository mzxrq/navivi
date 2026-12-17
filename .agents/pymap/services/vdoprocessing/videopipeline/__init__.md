# services/vdoprocessing/videopipeline/__init__.py

Notes moved out of `services/vdoprocessing/videopipeline/__init__.py`, by the name they explain (first line numbers as of the move).

## module

Video rendering pipeline, split by step:

- helpers.py: shared constants and small pure helpers
- gps_step.py: Step 1 — parse & clean GPS (process_gps)
- audio_step.py: Step 2 — TTS narration audio (generate_audio)
- attraction_step.py: Step 3 — ComfyUI attraction videos (render_attraction_videos)
- intro_step.py: post-Step-3 — title intro from a random attraction clip (render_intro_clip)
- render_step.py: Step 4 — map animation render (render_route_video)
- outro_step.py: post-Step-4 — end-of-video "places visited" outro, scrolling cards or grid (render_outro_clip)
- subtitle_step.py: Step 2b — .srt files from the narration (burned once, at export)
- timeline_step.py: Step 6 — the scenes' clips (scene_clips, legs_clips); runner.py joins them into timeline.json
- pipeline.py: orchestration entry points (run_full_pipeline, render_from_timeline)
