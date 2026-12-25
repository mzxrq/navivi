# services/render_pieces.py

Which pieces the next render makes. It asks the makers' own reuse checks wherever they can be asked without rendering
(`clip_state`, `finale_is_current`, `board_is_current`, the voice notes), so the two cannot drift apart. `run_full_pipeline`
logs `Estimate check` with every piece it guessed wrong.

## _OVERVIEW_PARTS, _LEG_PARTS

The parts of `.render_manifest.json` that make the overview or a leg again. They follow `_OVERVIEW_CHECKPOINT_PARTS` and
`_LEG_CHECKPOINT_PARTS`; a part added there belongs here too. A changed line color is in neither: the pipeline keeps the old
clips for it.

## _leg

A leg starting at waypoint `a` is `02_waypoint_<a+1>`, and is voiced by the waypoints after `a` up to its end. Which stop changed
is read from the manifest's `config.waypoints[i:label].field` hashes. A photo replaced under the same file name shows only in
`route.photos`, so every leg counts then.

## _server_starts

`_VoiceRun` stops the server before every fourth stop's text to free memory, and counts texts it reuses.

## pieces

Puts back the two switches (`set_route_only_legs`, `set_visit_all_stopbys`) and the JobConfigManager singleton: it also runs
inside a render.

## read only

The app asks for the estimate whenever a project is open, also while it renders, so predicting writes no file in it: the sub
course's config stays in memory (`read_sub_config`), a photo not sharpened yet counts its clip as to make instead of being
sharpened, and only a render writes an old clip's inputs record.

## _voice_length_changed

A voice can be made without its leg (spoken again in the editor, or a render cancelled after the narration). The leg follows the
voice's length, which the last render's manifest holds as a hash of three decimals. The overview's length also has the intro's lead
in it, so there a voice file newer than the clip is the sign.

## _Voice.script, _Course.parts, leg_ends
Also read by services/draft_timeline.py: the text a voice says, the hash of every input as it is now, and which stops
each walk runs between.
