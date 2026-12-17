# services/vdoprocessing/videopipeline/audio_step.py

Notes moved out of `services/vdoprocessing/videopipeline/audio_step.py`, by the name they explain (first line numbers as of the move).

## module

Step 2: Generate TTS narration audio.

This is the TTS domain's core module — services/cli/tts_commands.py is a
thin wrapper around generate_waypoint_audio()/stop_tts_server() below,
rather than reimplementing narration-field resolution and filename
conventions on its own (which is how the TTS audio filename scheme ended
up independently re-derived in four different places).

## is_unvisited_stopby

A stop-by the walker never goes to (see stopby_visits.visits_stopby), so
it gets no narration audio and no attraction video.

## is_skipped

The editor's "Skip in Video Export": only a pip card as the walker
passes - no narration audio, no attraction video, no stop.

## is_passed_only

The walker never stops here (an unconnected stop-by, or a waypoint
skipped in video export): no narration audio and no attraction video.

## no_narration_stop

Nothing to tell or show at this place: no attraction narration and no video of its own. It gets no
attraction clip; its photo only pops up as a card in its legs (no fullscreen), and the walk goes on.

## no_attraction

is_passed_only, except a Closed place: never walked to, but its attraction video (speaking its narration)
plays before the leg that passes it (timeline_step). Never for a place with nothing to tell (no_narration_stop).

## _ROUTE_ONLY_LEGS

Whether a leg speaks only its route (arriving) narration. On when the
project makes attraction videos (the pipeline sets it, see
set_route_only_legs): each waypoint's attraction clip plays its
attractionNarration, so the leg speaking it too played the same text twice,
back to back. Off (the CLI modes, or attraction videos turned off): the leg
carries both, since nothing else would speak the attraction text.

## has_own_attraction_clip

The waypoint gets an attraction clip that speaks its attraction text:
it has that text and a photo (attraction_step makes clips from
popup_image), and the walker actually goes there.

## base_narration_script

The narration the user wrote for a waypoint, timing cue tags included
(see localization/cues.py). The waypoint editor writes narration as
separate arriving/attraction legs (see WaypointEditor.tsx);
"script"/"narration"/"voiceover" are only for older job_config.json files
that predate that split. With route-only legs (see _ROUTE_ONLY_LEGS) a
waypoint with its own attraction clip keeps only its arriving part.

## raw_narration_script

The narration with its cue tags: the version narration_step stored
(attached in memory as `_cued_script`) when there is one, else the user's.

## apply_cued_scripts

Attaches each waypoint's stored cued script to the in-memory waypoint as
`_cued_script`. job_config.json itself is never touched. Returns how many
cued scripts.

## overview_tagged_script

The overview narration with its cue tags: the version narration_step
stored (auto-placed {n} / {go}) when it was made from this exact script,
else the user's own.

## overview_pieces

(opening, rest) of the tagged overview narration. When the voice starts on the intro, the opening
(before {start}) is voiced on its own, so editing it re-voices only the intro and the overview's
audio and cues stay as they were (its render is reused); the rest starts with {start}. (None, whole
script) when there is no intro voice or no opening.

## _resolve_narration_script

The spoken text of a waypoint's narration: its script without cue tags.
TTS and subtitles both go through this, so a tag is never read aloud or
burned onto the video.

## _resolve_attraction_narration_script

The attraction clip's OWN narration — attractionNarration alone (or
the legacy "narration" fallback), deliberately never arrivingNarration.
Distinct from _resolve_narration_script, which combines both for the
waypoint's arrival/leg audio: reusing that combined audio on the
attraction clip would replay the arrival narration there too, which is
wrong even when attractionNarration IS set, and especially wrong when
it's blank — the combined script is then 100% arrival narration, with
nothing about the attraction at all.

## _text_marks

What a clip's note must record beyond the voice: the high/low patterns of its dictionary words, and for a
non-Japanese clip how its text was chunked and, for Qwen3, the language it was read in. Empty for a Japanese
clip without patterns, so clips made before these marks stay valid.

## require_some_voice

Fails the run when stops have scripts but not one voice clip was made (a dead or unreachable voice
server): every stop's TTS failure is only logged, so the render used to finish silent as a success.

## project_dictionary

The pronunciation words a project's narration uses: the app-wide ones plus its own (as the single-stop
retakes use them; with the project's alone, a full render re-voiced their audio without the app-wide words).

## _kanji_first

An auto word the analyser already reads the same way goes to the voice in kanji, which keeps its intonation; the place-name
check hears it back and only a misread one is retaken spelled out (三輪神社 said みらじんじゃ). A ruins name is always spelled
out: in a sentence the analyser reads its 寺跡 じせき even when it reads the name alone right.

## _spoken_form

How a dictionary word is spelled out for the voice, or None when it has no reading.
A hiragana reading is spoken in katakana, so the engines take it as one word instead of splitting it.

## _replace_words

`word` -> `spoken` only where it is whole words: 場 → バ must not turn 場所 into バ所 (2026-10-23).
Without the analyser, every occurrence as before.

## apply_pronunciation_dictionary.entries

Longest words first, so 三段壁 is replaced before a shorter entry such as 三段 can cut into it.
Typed entries can carry stray spaces ("Kisshousouji "), which glue or miss the word.

## generate_attraction_audio_for_waypoint

`retake` / `redo_pieces`: see _speak. Generates (or reuses) one waypoint's attraction-only TTS audio, in
its own "04_attraction_" filename namespace (see
helpers.attraction_audio_filename) so it's never confused with — or
accidentally overwritten by — that same waypoint's combined arrival+
attraction audio (helpers.waypoint_audio_filename). Returns None (no
audio, no subtitle, nothing muxed) when attractionNarration is blank —
the attraction clip should stay silent rather than inherit whatever
text the arrival narration happens to carry.

## generate_overview_audio

Generates (or reuses) the TTS audio for job_config.json's top-level
"overview_narration" script (OverviewPanel.tsx). When the voice starts on
the intro, its opening is a separate file (overview_pieces), returned under
"intro". Returns None when the field is empty/missing. `retake` ("intro" or
"overview"): that file gets a new take even when its words are unchanged;
only its sentences at `redo_pieces` (voice_pieces.listing order) when given.

## _speak

Voices a narration file, reusing its kept sentences (voice_pieces.py) when `project_dir` is given.
`retake`: a new take past every cache; with `redo_pieces`, only those sentences, the rest keep their audio.

## _voice_piece

One overview narration file: reused while its spoken text and voice are unchanged. When the text changed,
only the edited sentences are voiced again: its sentences are kept in the project (voice_pieces.py,
.navivi/voice_pieces/<file>). `retake`: an unchanged file is voiced anew past every cache, so it differs from
the last take; with `redo_pieces`, only those sentences are.

## _voice_piece.(line 617: `clean, cues = strip_cues(tagged)`)

Where each cue ({start}, {1}, {2}, {end}, {scene}) falls in the real audio: the
overview animation lands its stops on them (overview.py), the intro its scene cuts.

## _keep_old_voice

NAVIVI_KEEP_VOICE=1: a recording on disk is kept although its text changed, and its note is
updated so later runs keep it too. shortcut: an env var for a one-off run, a setting if users need it.

## _spoken_text_matches

Whether the audio already on disk speaks `script` (as `tts_script`, after
the pronunciation dictionary). Audio made before this note existed spoke
the full arriving + attraction text without the dictionary, so without a
note that is what it is taken to say.

## generate_waypoint_audio

`retake` / `redo_pieces`: see _speak. Generates (or, if already present and not `force`, reuses) one
waypoint's TTS audio and its pause/duration analysis. Raises ValueError
if the waypoint has no narration text — callers decide whether that
should abort (CLI, fail-fast) or be padded over and continued past
(the pipeline's generate_audio(), which needs every waypoint
represented, narrated or not).

## existing_audio_data

The result generate_audio() would give, built only from the narration
audio already on disk: no TTS server is started and nothing is generated (a
missing clip counts as silent). For the stand-alone overview / residential
commands, which must still follow the narration (its length and cues).

## stop_tts_server

Force-stops the TTS server immediately after use — its idle timeout
would otherwise keep it loaded in VRAM, contending with the attraction
step's ComfyUI/SDXL pipeline right after.

## _VoiceRun

One generate_audio call: the narration made so far (index-aligned with the waypoints) and what makes it.

The lists fill as the run goes, so a failure midway can still hand back what was already made.

## _VoiceRun.__init__.self.tts_call_count

Shared across the overview call AND both waypoint loops (arrival+attraction combined, then
attraction-only) — restarting only within one loop's own `idx % 4` used to reset the count back
to zero the moment the second loop started, so a project with ~19-20 narrated waypoints ran
roughly double the TTS calls with real restarts only happening in the first half, then went
15-20+ calls straight through the second half with no restart at all -- long enough for the TTS
server to exhaust RAM/VRAM on a CPU run and hang/crash partway through.

## _VoiceRun.pad_to_waypoints

[NOTE] [TTS] Pads out to one entry per waypoint (rather than discarding) so a mid-loop failure still
returns whatever audio was already generated, index-aligned with the waypoints.

## _VoiceRun._maybe_restart_tts_server.(line 917: `if (tuning.free_ram_gb() or float("inf")) < tuning`)

Low RAM: restart the server right now instead of waiting for
the every-4-calls schedule below.

## _VoiceRun._speak_legs.(line 997: `if not isinstance(wp, dict) or is_passed_only(wp) `)

Check upfront, before ever showing "Generating..." or
touching the TTS server — a waypoint with no narration
text has nothing to generate, so skip it outright instead
of attempting (and silently failing) the call.

## _VoiceRun._speak_legs.(line 1013: `await self._maybe_restart_tts_server()`)

Proactively restart the TTS server every 4 calls (shared
counter with the attraction-only loop and the overview call)
to prevent RAM/VRAM exhaustion on long CPU runs. It will
auto-restart on the next call.

## _VoiceRun._speak_legs.(line 1025: `self.subtitle_paths.append(None)`)

Subtitles are built by subtitle_step.build_subtitles() from
these audio_paths, not here.

## _VoiceRun._speak_attractions

Each waypoint's own ATTRACTION-only narration (see _resolve_attraction_narration_script).

Its own pass rather than interleaved with the arrival one, since it needs to run (and correctly append
None) regardless of whether that pass's `continue` branches fired for this same waypoint.

## _VoiceRun.speak_all

[NOTE] [TTS] Awaits each narration in order, so despite being async the TTS calls run fully
sequentially, not concurrently.

## generate_audio

Generates Irodori TTS audio based on the parsed route, via the same
IrodoriTTSClient + AudioProcessor pair services/cli/tts_commands.py's
test_tts/test_tts_all use (both now go through generate_waypoint_audio()
above, rather than each maintaining their own copy of this logic).

Checkpointing: if a waypoint's audio file already exists (unless
`force`), the TTS call is skipped — but the file is still re-analyzed
via AudioProcessor so audio_durations/audio_pauses stay populated for
downstream steps.

## generate_audio.(line 1122: `logger.error(`)

exc_info=True (not just "%s", e) because some exceptions on this
path (httpx.ConnectTimeout, bare RuntimeError()) stringify to ""
-- without the traceback those produce a log line reading "...
encountered an error: " with nothing after the colon, no way to
tell what actually happened.
