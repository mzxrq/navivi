# services/vdoprocessing/videopipeline/intro_step.py

Notes moved out of `services/vdoprocessing/videopipeline/intro_step.py`, by the name they explain (first line numbers as of the move).

## module

Build a short title intro from a random waypoint image (Ken Burns
zoom-in + centered title) — needs only job_config's waypoints, so it has no
dependency on any other step's rendered output.

## plan_intro_seconds

How long the intro lasts when the overview voice starts on it: the fade
from black plus the voice's opening (up to its {start} cue), within
INTRO_MIN..MAX_SECONDS; the default slideshow length when the script has no
{start}. None when the voice doesn't start on the intro (setting off, no voice).

## intro_voice_seconds

The intro's length when the opening narration is its own file: the fade from black, the voice,
a short breath after it; whole frames, so the overview's cache stays stable.

## place_overview_voice

Builds the intro (`render(seconds, cue_times)` -> clip path or None) and places the overview voice:
the intro's length and scene cues, and the overview's cues and audio length as seen from the overview
clip's start. The opening as its own file (audio_step.overview_pieces): the intro lasts that voice and
the overview's voice starts INTRO_MAP_LEAD_SECONDS in, so editing the opening never moves the
overview; with no intro clip the opening plays at the overview's start and its voice follows. One
older file: the intro lasts up to the {start} cue and the overview's cues shift back by it
(`voice_start`: timeline seconds that voice starts at).

## scene_cuts

Intro seconds of the opening's {scene} cues (scene2, scene3, ...): the voice starts
INTRO_VOICE_LEAD_SECONDS into the intro.

## photo_cuts

[(intro seconds, photo path)] for the opening's {photo:X} cues, in order: X is a stop's name (or part of
it), its first photo is used; {photo:X#3} uses its 3rd (the first when it has fewer). An X matching no stop
with a photo is skipped (logged).

## render_intro_clip

Builds the project's intro clip: a randomly-chosen waypoint popup
image (a fresh pick every call), animated with a gradual zoom-in and
the project's name burned in, centered. Returns None (never raises) if
no waypoint has a popup image or generation fails — an intro is
optional, not something that should hard-fail a pipeline run.
`duration_sec` fits it to that length (plan_intro_seconds). The text-led
styles (settings.intro_style) use `attraction_videos` (None: whatever is in
the project's attraction folder) and cut where the voice says {scene} (`cue_times`).

## intro_heading

Kicker (settings.intro_location), title and subtitle shared by the intro
and the outro. The subtitle gets " · N places" (か所 in Japanese) unless settings.intro_place_count
is false.

## intro_text_item

The intro's kicker + title + subtitle as a text-track item: each line's
text and its style (settings.intro_*_style). Times are filled in by
the timeline, which spans it over the intro clip.

## cued_heading

The heading shown from the opening's {open} until its {close} (the voice starts
INTRO_VOICE_LEAD_SECONDS into the intro); unchanged without them.

## intro_text_items

The intro's text-track items: the heading (intro_text_item) for the slideshow; for a text-led
style one item per scene with its line (intro_lines) and look (INTRO_STYLE_SCENES[...]["text"]),
timed inside its scene.
