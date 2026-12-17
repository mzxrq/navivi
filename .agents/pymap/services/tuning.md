# services/tuning.py

Notes moved out of `services/tuning.py`, by the name they explain (first line numbers as of the move).

## module

The pipeline's hand-tuned constants (speeds, colors, timings, model settings), in one place.
Per-project overrides come from job_config.json's settings; these are the fallback defaults.

## GPU_STAGE_COOLDOWN_SECONDS

Pause between the attraction (ComfyUI) stage and the Chromium route stage: two GPU loads back to back hit
thermal shutdowns on an 8 GB laptop GPU (RTX 5060). Skipped when attraction videos are off.

## GPU_COOLDOWN_START_C

Before each Wan clip (gpu_cooldown.py): at START_C or hotter, wait until RESUME_C (polled, at most MAX_WAIT).
Still-photo clips skip it.

## ffmpeg_thread_args

The -threads args every ffmpeg subprocess call site should splice
into its argument list, right after the ffmpeg binary path.

## ffmpeg_pipe_log_args

For ffmpeg fed frames over stdin with stderr piped: no -stats, whose
progress fills the unread pipe and deadlocks the frame writes.

## MIN_FREE_RAM_GB

Before each heavy stage, ensure_free_ram frees memory (gc, stopping servers) or stops the run with a clear
message instead of swapping. settings.min_free_ram_gb overrides; 0 turns the guard off.

## ensure_free_ram

Returns once at least `min_free_gb` (default MIN_FREE_RAM_GB) is free.
If not: runs gc, calls `relief` once (stop a server, ...), and polls until
memory recovers. Raises MemoryError after `timeout` seconds.

## line 104: `from services.video_text import labels_for as _lab`

Video text comes from assets/config/labels_<lang>.json (services/video_text.py); LABELS_JA and
PIPELINE_LABELS remain for older callers.

## MODE_ALIASES

Modes treated as another everywhere (speed, icon, colors): "direct" and "draw" are walking, "curve" is the
editor's Fly choice. Apply when a mode is first read from job_config.

## REPORTED_MODE_SPEED_KMH

REPORTED: real-world speeds for distance/time when there are no GPS timestamps.
ANIMATION_SPEED_KMH: the one on-screen pace of every mode (settings.animation_speeds_kmh overrides per mode).

## WALKING_ASCENT_M_PER_HOUR

Naismith's rule: each 600 m of climb adds an hour to a walk. Added to the flat time (km / walking speed) of a leg
whose recorded elevation is known; a leg without elevation keeps the flat time.

## START_PIN_COLOR

The map editor's NaviPin.tsx uses these same hues at full saturation; the walk-style
overview video softens them into a muted "editorial map" palette (same hue family, so
a pin's color still reads as the same role as in the editor, just toned down to sit
next to the muted route line/cards instead of clashing with it).

## CARD_NAME_BREAK_BEFORE

A two-line pop-up card breaks a Japanese place name here, so no word is cut: before one of these words, after a
space or one of these characters (友ヶ島|野奈浦桟橋, タカノス山|展望台).

## DEFAULT_LINE_BORDER_COLOR

A wider stroke under the route line keeps it legible over busy tiles. settings.route_line_border_color (BGR)
and route_line_border_thickness (px per side, 0 = none) override.

## DEFAULT_CARD_BORDER_THICKNESS

0: every card (popup and summary) reads its edge from its soft drop shadow alone,
matching the popup card's deliberately borderless look instead of a drawn outline.

## MIN_TEXT_PX

Smallest text anywhere in the video, px at 1080p (about 13 pt on a phone held sideways). A card caption that
cannot be this big is left off the card (the pin number and the narration carry the name).

## SPOTLIGHT_WIDTH_PX

Course overview "spotlight": as a stop's card pops up it grows to SPOTLIGHT_WIDTH_PX (photo width at 1080p) with the
name inside the photo at SPOTLIGHT_FONT_PX, holds, then settles back to its small card (SPOTLIGHT_SECONDS in all,
SPOTLIGHT_EASE_SECONDS each way). The small cards are as big as 20 of them fit; this is where the name is readable.

## SPOTLIGHT_MIN_SECONDS

Course overview: spotlights never overlap, and a card is not drawn at all until its turn. Every card gets one: a
stop said soon after another gets what is left until the next cue, but never less than SPOTLIGHT_MIN_SECONDS (a crowd
of stops runs a little behind the voice).

## DEFAULT_SUMMARY_CARD_STYLE

Summary card template: "glass", "taskbar", "stacked" or "columns" (cards.py create_summary_card_*);
settings.summary_card_style overrides.

## OVERVIEW_THEMES

The overview's design themes (settings.overview_theme). "current" is today's look; a theme may set "card_style"
(the totals card's design, over the project's summary_card_style). An unknown name behaves as "current".

## SUMMARY_CARD_FIXED_DISTANCE_SAMPLE

"columns" card: every column's text area is at least as wide as these
sample strings, so the card keeps one width whatever the values are.

## DEFAULT_UI_THEME

Summary card, top banner, corner HUD labels and popup caption cards.
job_config.json's settings.theme wins (top-level "theme" too, but only when
it is exactly "light"/"dark" — that key is normally the trip's narration theme).

## line 256: `"light": {`

Washi paper / sumi ink / shu (stamp red) -- the same palette as the scrapbook outro
(OUTRO_SCRAPBOOK_*), extended across every overlay so the whole video reads as one piece.

## line 263: `"pill_bg": (204, 98, 86, 255),  # accent (#CC6256)`

Fully opaque, unlike card_bg -- a translucent pill let a map place-name tag sitting right behind it
(also accent-colored now) show through as a ghosted double-text wherever the two coincidentally overlap.

## ACCENT_COLOR

The one accent, theme-independent -- used only on the single active/current element per frame (the "heading
to" destination banner, the compass needle), never as a fill.

## RESIDENTIAL_MIN_ZOOM

Minimum zoom of a leg's map, so a path that bulges or loops can't zoom out until labels are unreadable.
Only when the two pins are within MAX_PIN_DISTANCE_M: forcing it on a long car/ferry leg multiplied the tile
download ~4x per zoom level and never finished.

## LEG_FRAME_PADDING

How the whole walk is framed for the leg's locked camera. Smaller padding and a higher zoom cap both
zoom in; the two margins reserve clear bands for the HUD and the burned-in caption AND decide where the
path sits vertically -- the path is centred between them, so a bigger bottom margin lifts it up the frame.

## LEG_FRAME_PADDING_BY_SPAN_KM

Whole-leg camera padding by the leg's own bounding-box diagonal (km): short legs zoom in tighter, long
legs keep more breathing room. Mirrors OVERVIEW_PADDING_BY_SPAN_KM.

## ARRIVAL_RECENTER_TARGET_FRAC

On arrival, the camera slides so the destination pin lands at this fixed screen spot (share of width/height)
instead of wherever the whole-leg locked frame happened to leave it -- so the arrival photo card (which
floats above the pin) always has room, and the pin's own name pill always has room below it.

## RESIDENTIAL_SHOW_COMPASS

Leg HUD compass under the destination pill: north-up dial, the needle follows the heading measured over
+/- HEADING_WINDOW_M of path so GPS wiggles don't make it twitch.

## DEFAULT_MERGE_STOPBY_WAYPOINTS

A stop-by merges into the leg around it (its pin shown in passing) instead of getting its own leg.
settings.merge_stopby_waypoints overrides.

## DEFAULT_AUTO_OVERVIEW_CUES

{n}/{go} cue tags placed automatically in a hand-written overview narration (tags only, the user's own win).
settings.auto_overview_cues overrides.

## DEFAULT_AUTO_NARRATION_CUES

A leg narration without cues gets them automatically, so the walker has arrived when the attraction text
names the place. Tags only, the user's own win. settings.auto_narration_cues overrides.

## DEFAULT_OVERVIEW_DESCRIBE_STOPS

A numbered stop is described while the walk overview waits there (from its narration).
settings.overview_describe_stops overrides.

## DEFAULT_OVERVIEW_STYLE

The overview video type, each with its own script (settings.overview_style):
"walk"   - the walker travels the route and stops at each place (overview_script.build_tour_script);
"course" - the whole route is shown first, then traced, with the stop-bys
           last; the course-guide script (overview_script.build_course_script).

## OVERVIEW_CARD_MAX_SCALE

The overview's cards (RingLayout._layout_ring_cards): one size for a whole video, the largest at which every card
fits, from MAX (times the frame height over 1080) down in SHRINK_STEP steps, with no minimum.

## OVERVIEW_CARD_CLEAR_LINES_MIN_SHARE

The cards shrink further so no leader passes under another card, but never below this share of the largest size
at which they all fit; past that, the size with the fewest such leaders wins.

## OVERVIEW_CARD_GROUP_LINK_PX

The free layout (spatial_renderer/card_spots.py), px on a 1080p frame: pins this close are one group; a leader's
longest reach; how much farther a card may sit to point away from its group; the clear space between two cards,
between a card and the frame's edge, and either side of the route line.

## CARD_BADGE_PX

The pin-number badge on a card's top-left corner: its size at 1080p and how much of it sticks out past the card
(up and left). Cards are laid out that much further from the banners, so the badge never runs into one.

## OVERVIEW_CARD_LEADER_ROUTE_PX

A card whose leader would run over the route line is ranked this much worse (px of leader), so it goes round to
the other side of the line whenever it has a spot there within reach; it still takes the crossing one when it has none.

## OVERVIEW_CARD_FREE_MIN_SCALE

The smallest card the free layout is tried at (a share of the 210 px card at 1080p); smaller than this, or where
no size works, the cards go to the nearest free spots instead (RingLayout._layout_ring_search).

## OVERVIEW_MAP_CARD_SCALE

"map" overview: each main stop's photo pops up this much bigger than a walk card, then slides over to its leg
card (spatial_renderer/map_style.py, popup_box.slide_to_card). Its timings: addons/builtin/map/storyboard.json.

## DEFAULT_LEG_DIRECTIONS

The arriving script the course style writes from the route (localization/leg_script.py):
"brief" = one sentence, the overall direction only; "turns" = every turn on the way.
Overridable per project via job_config.json's settings.leg_directions.

## COURSE_TRACE_COLOR

The "course" overview (spatial_renderer/course.py). The traced line is one
accent over the whole planned route (settings.course_trace_color overrides).

## LEG_CARD_MARGIN_PX

Leg summary card margins. The card image has 14-20 px of transparent shadow, so the visible gap is about
this + 14 px (right) and this + 20 px (bottom); a lower bottom margin moves the card down.

## LEG_ELEVATION_CARD_SIZE

The leg's elevation profile (only with settings.show_route_heatmap and GPX heights): px on a 1080p frame,
bottom-left, level with the summary card. pydeckrecorder/elevation.profile_card draws it.

## COURSE_CUE_WINDOW_SECONDS

A place the trace only passes may be reached up to this long after its cue (never before it),
so the pace between cues stays natural; every cue still lands within 0..this.

## OVERVIEW_RECAP_HOLD_SECONDS

The totals card comes in at the script's {distance} cue and the video holds on it at least this long
(project setting overview_recap_hold_seconds).

## NOTICE_RAIL_GAP

The progress rail starts NOTICE_RAIL_GAP frame px right of the last notice up; with less room than
RAIL_MIN_WIDTH_PX (on a 1080p frame) for its markers it is not drawn.

## COURSE_STOPBY_STAGGER_SECONDS

Stop-bys (then closed places) come one at a time across their sentence: at least _STAGGER apart,
at most _MAX_STEP, so a long sentence with few places still shows them early on.

## COURSE_TOP_BAND_FRACTION

Share of the frame kept clear of the route at the top (headline) and bottom (subtitles, stats card,
stop-by notice), on top of OVERVIEW_PADDING_BY_SPAN_KM.

## COURSE_OPEN_ZOOM

The course map is fetched this much wider than the route's own framing, for the badges' room; the
video opens on the route's framing and eases out to the whole map (open_zoom_seconds, addons/builtin/course/storyboard.json).

## CLUSTER_PIN_WIDTH_RADII

Every overview style: while the trace or the walker passes a cluster of stops (the storyboard's cluster_min_stops
or more, each within one pin's width of the next on screen), the map eases in on it (at most _MAX on a cropped
still, softer past ~1.5x) and back out once it has left, each ease taking _EASE_SECONDS.

## PACE_SLOW_FACTOR

Leg script cues {slow} … {/slow} / {fast} … {/fast}: the walker's pace there against the rest of its piece (the
rest makes up the time, so arrival stays on the cue). Per project: settings.pace_slow_factor / pace_fast_factor.

## VIEW_WAIT_SLOW_SECONDS

{view wait slow}: the walker slows (to 40% pace) over this long before the street view spot (at most half that
stretch), still arriving on the {view} cue.

## RESIDENTIAL_WIDE_BBOX_MULTIPLIER_LOCAL

The same for a short in-town leg (pins within RESIDENTIAL_MIN_ZOOM_MAX_PIN_DISTANCE_M): 2.5x took in
unrelated hills and bays.

## line 480: `"walking": (120, 105, 90),  # muted slate`

Muted slate-ink instead of UI-blue, so the traced route reads as a drawn map line
rather than the same saturated blue as the numbered pins/accent (editorial redesign).

## ENDING_HIGHLIGHT_PYDECK_ZOOM_BOOST

GL ending (settings.enable_gl_ending_zoom): one continuous re-rendered deck.gl zoom from the wide map in.
Maximum zoom-in in log2 steps (7 = street names legible); choose_route_focus_view backs off from it when
the route line would leave the frame, so raising it only allows more zoom.

## OVERVIEW_POPUP_MIN_TRIGGER_GAP_SECONDS

Minimum gap between two popups triggering, so a cluster of stops doesn't pop on one frame.
Short: cards should arrive with the traveler, not queue up behind it.

## OVERVIEW_TOP_CARD_CLEARANCE

Px kept free at the top of the overview (screen-edge breathing room; the
"next stop" banner this used to clear for was removed — see git history).

## RECAP_LINE_COLOR_PALETTE

Recap leader-line/border colors, cycled around the ring so neighbouring cards differ (BGR, Tableau10-based,
distinct from the route and pin colors).

## POPUP_POSITION_LOCK_SECONDS

A shown card's position is locked this long, so a newcomer can't push it to a new spot mid-display
(other cards still avoid it).

## STOPBY_BATCH_SECONDS

Each unconnected stop-by's card in the batch at the previous stop, per card. Below the 2 s floor on purpose:
they are passed, not visited, and a long batch freeze pushes later cued stops late.

## STOPBY_VISIBLE_FRAME_PAD

A farther stop-by still pops on the way (instead of the camera fly-out) only while it is visible in the leg's
locked framing (`leg_sequence._in_leg_frame`): the path fitted to the frame's shape, grown by this each side.

## RECAP_CARD_HOLD_SECONDS

Walk style, cards_stay on: every stop's full photo card stays up for the whole walk, so at the
recap they are all still on screen. This is how long that picture is held before they all
become their pill badges (see _render_recap_and_summary) — without the pause the change lands
the instant the walker stops and reads as a glitch rather than a step.

## OVERVIEW_PADDING_BY_SPAN_KM

Overview map padding by route size: (span_km ceiling, padding) pairs, first that fits wins. The map is cut
to exactly the padded box, so small routes need a tight crop to be followed.

## OVERVIEW_PADDING_CROWD_STOPS

...and more room again once there are many stops to show: every one of them wants a card or a pill badge
somewhere clear of the route, and on a 20-stop route the span alone leaves nowhere to put them. Added per
stop above the threshold, on top of the span's own padding, up to OVERVIEW_PADDING_MAX.

## PIN_POP_SECONDS

Overview: a reached pin grows from its tip with a slight overshoot over this long.
Slower than a snappy UI pop (was 0.35) for a more deliberate, editorial reveal.

## POPUP_NEAR_DIRECTIONS

Beside-the-pin cards are tried this close around their pin first (directions, max leader px, extra px for
the far side); only when nothing fits does the wider side-of-frame search run.

## STOPBY_REOPEN_HOLD_SECONDS

A leg piece after a stop-by opens on its photo fullscreen, shrinks into its card above the marker, holds
the card, then the walk resumes.

## LEG_PRIOR_TRAIL_FADE_SHARE

The leg before's line fades out over this share of that glide, at its end: kept longer it read as part of the
new leg, a line running from the departure pin to nowhere (2026-11-27).

## STOPBY_PIECE_HOP_SECONDS

The camera glide into the next piece's framing after a stop-by's photo. It opens that piece, and the piece's
narration waits for its whole opening, so a long one is dead air before the voice (was a hard-coded 1.5 s; 0.6 s
with a zoom-out "hop", which the user found jumpy).

## COMFYUI_MODEL

"5b": Wan2.2-TI2V-5B-Turbo (below).
"a14b": Wan2.2-I2V-A14B + Lightx2v 4-step LoRAs. Fills 32 GB of RAM, invented a cyclist, and the PC hit
  HYPERVISOR_ERROR during its test (2026-10-01).
"fun_camera": Wan2.1 Fun Camera 1.3B. Fits 8 GB but smears small text (kanji signs) at 480p.

## COMFYUI_A14B_HIGH_UNET_NAME

A14B files; same exact-filename rule as COMFYUI_UNET_NAME. Q3_K_S (~6.5 GB) is the quant most likely to
stay in VRAM; Q4_K_M (~9.7 GB) always offloads.

## COMFYUI_RESERVE_VRAM_GB

--reserve-vram (GB) for ComfyUI: load only what fits and stream the rest, instead of spilling into shared
GPU memory.

## COMFYUI_UNET_NAME

Must be the exact filename in bin/ComfyUI/models/diffusion_models: a wrong name silently turns every clip
into the plain pan/zoom fallback.

## COMFYUI_STEPS

Turbo settings from the model card (4 steps, euler/simple), but CFG 2: at CFG 1 the negative prompt is
skipped and Wan adds vehicles, people and props. Above 1 each step costs ~+40 s per segment.

## COMFYUI_MIN_FRAMES

Wan frame counts are 4k+1. The maximum is kept short: longer clips crashed mid-sampling on 8 GB (VRAM).
If crashes come back, lower the resolution, not the steps (Turbo is distilled for 4).

## COMFYUI_WIDTH

480p is what fits next to an offloaded 14B expert on 8 GB; 848 keeps
the aspect near 16:9 for the upscale to 1920x1080.

## COMFYUI_CFG

The Lightning LoRAs are distilled for CFG 1, which skips
COMFYUI_NEGATIVE_PROMPT (see COMFYUI_CFG) - watch for invented
people/vehicles.

## COMFYUI_EXTEND_MAX_SEGMENTS

A narration longer than one segment chains more segments, each started from the previous last frame
(colour-matched back to the photo, so drift can't compound). At most 5 per photo (the user's choice, ~13 min
GPU); the rest is filled by the tail below. None = no cap, 1 = no extension.

## COMFYUI_CHAIN_LAST_FRAME

True: each segment is its own ComfyUI job from a PNG of the previous last frame (colour-matched first),
joined with ffmpeg. False: the old single graph (faster, but drift carries through, one prompt).

## ATTRACTION_CHAIN_TO_FULL_LENGTH

Uncapped chain: it reaches the narration's end, so the tail is skipped. With a cap, a gap over 1 s is still
filled by slow_move. False: slow_move fills any gap over 1 s.

## ATTRACTION_REGENERATE_FOR_LONGER_NARRATION

A longer narration reuses the kept photo clips and fills the extra time on the CPU (the user's choice,
2026-10-08). True: generate again on the GPU.

## ATTRACTION_SLOW_MOVE_STYLE

How time left after the animation is filled (only when the chain is capped short of the narration):
"zoomout" eases back out to the full picture; "drift" a slow random push-in; "photo" dissolves to the
photo and holds; "reverse" plays the animation back and forth. "drift" since 2026-11-07: the user doesn't want
the clip to end on the whole original photo.

## ATTRACTION_COLOR_MATCH

Wan grades its clips, so each Wan clip's colours are pulled back to its photo (color_match.py): per-frame
LAB mean and spread at this strength, averaged over SMOOTH_SECONDS so it can't flicker.

## COMFYUI_NEGATIVE_PROMPT

Wan2.2's standard negative prompt plus: duplicated/invented objects, people, foreground objects and hands
(a gadget rose from the bottom edge), new shadows, colour grading, warped text and signs, CG looks, body
parts (walk-ins invite feet). Only ONE of Wan's anti-static terms: without it the 5B barely moved, with all
four it orbited wildly (2026-10-02).

## _COMFYUI_AMBIENT

Motion-first prompts: the photo decides the look, the prompt only says how the camera moves. Unwanted things
live in the negative prompt (T5 ignores "no"); no "fixed"/"locked" (read as don't move); constant speed
(chained segments would stutter at each seam).

## line 853: `"walkpanright": _motion_prompt(`

Walking pans: a gimbal carried forward at eye height while turning -
"gimbal", not "first-person", which invites the walker's feet and hands.

## ATTRACTION_ZOOM_STYLE

Presets made by LTXV-13B 0.9.8 distilled (Q3_K_M) between two real crops of the photo (first and last frame
pinned, so it can't wander). Dolly In/Out: "ltxv" (the user's choice, 2026-10-07), "dolly" = 3D-photo dolly
on the CPU.

## ATTRACTION_AI_SURROUNDINGS

AI wide shot ("walkai"): the photo in the middle, the ring around it outpainted by SDXL (GPU).
False or a failed outpaint = a crop of the photo.

## ATTRACTION_SECOND_SHOT

A second, closer shot of the same photo after the chosen move, joined by a dissolve. "auto": picked from
ATTRACTION_SECOND_SHOT_MOVES by what the photo shows (depth + saliency, CPU); "random": seeded per photo;
a move name fixes it; None = the chosen move only.

## LTXV_CONTINUE

One ~8 s move rendered as two halves. Off (2026-10-23): the halves never met cleanly; LTXV_FRAMES = 161
renders the move in one pass.

## LTXV_HALVES_TRAVEL

A two-half clip travels this many times the single clip's path. Dollies stop at DEPTH_MAX_DOLLY (the 3D
photo stretches past it).

## LTXV_FREE_MOVES

Moves with no pinned last frame: LTXV walks into the place from the whole photo (it may show what the
photo doesn't). "walkai" starts from the AI wide shot instead.

## LTXV_FREE_MOVE_FALLBACK

A free move chosen in the editor is rendered as this pinned move instead. None = the free POV walk the
user wants (test23).

## LTXV_SMALL_PHOTO_WALK_FALLBACK

The pinned walk becomes this when its tight crop is too small (ATTRACTION_SECOND_SHOT_MIN_SOURCE_PX):
"walkai" = from the AI wide shot into the photo, "walkshort" = zoomin's crops with the walking prompt.

## LTXV_CROP_WIDTH

Keyframe crops, as shares of the widest 16:9 window: pans slide CROP_WIDTH edge to edge, zooms go
ZOOM_WIDE -> ZOOM_TIGHT, the second shot CLOSE_WIDE -> CLOSE_TIGHT, all around the middle.

## LTXV_DEPTH_KEYFRAMES

Moves pinned to 3D-photo views (parallax_generator) instead of flat crops, which LTXV turned into a flat
slide. Pans step DEPTH_TRUCK sideways while turning DEPTH_PAN; dollies travel DEPTH_DOLLY.

## LTXV_WALK_ANCHOR_DOLLY

Walk In softly pinned to a 3D view ahead, if added to LTXV_DEPTH_KEYFRAMES. Off: LTXV held still, then
jumped to the anchor.

## LTXV_WALK_QC_MIN_INLIERS

A free walk is cut where it leaves the photo (clip_qc.scene_lost_frame: too few epipolar inliers). Under
MIN_SECONDS kept: rendered again with a new seed, up to ATTEMPTS times.

## LTXV_PROMPTS["walkai"]

"walkback" has no recipe: it is "walkin" played backwards, ending on the real photo.
"walkai" walks from the AI wide shot (the gentle walkfwd wording only drifted).

## ATTRACTION_SECOND_SHOT_STYLE

Second shot as a walk inside the place: "walk" = from LTXV_WALK_PROMPTS; None = LTXV_PROMPTS (the walk
prompts zoomed during pans and added a visitor).

## SIGN_LOCK

Video models redraw kanji as kanji-like shapes, so the photo's own sign pixels are tracked into every LTXV
frame and pasted back. Only with "Sharpen photos" on (settings.upscale_popup_images).

## ATTRACTION_GENERATOR

"shots": Wan shots from the photo, each cut where QC finds it going bad, then a parallax move for the rest.
"parallax": the parallax move only (no GPU). "chain": the old last-frame chained Wan segments.

## ATTRACTION_QC_MAX_BAD_FRACTION

QC (clip_qc.py): 32 px patches looked up in the photo where the camera model puts them. Calibrated on clips
where a cut-off banner grew into an invented sign (3-4 bad patches) vs clean moves (0).

## PARALLAX_DEPTH_MODEL

3D photo (parallax_generator.py): Depth-Anything-V2 Small on the CPU, the photo split into depth LAYERS.
The nearest things get the full motion, the farthest FAR_WEIGHT of it. Pans truck PAN (+ a PAN_PUSH dolly),
zooms dolly ZOOM with an ARC sideways drift.

## PARALLAX_LAMA

What a moving foreground uncovers is filled by LaMa (CPU, ~5 s a photo, downloaded on first use);
without it OpenCV's Telea fill smears.

## PARALLAX_WALK_DOLLY

POV walk: dolly forward (extra scale for the nearest things), step dip and sway (shares of the frame), head
roll in degrees.

## PARALLAX_MOTION_BLUR_SAMPLES

Film finish: motion-blur sub-frames, focus-pull blur (px sigma; 0 = off, it left the subject soft),
vignette, grain (0-255 std).

## DEFAULT_UPSCALE_POPUP_IMAGES

Photos smaller than MIN_W x MIN_H get an ESRGAN pass in ComfyUI, so fullscreen photos and Wan's input aren't
soft. settings.upscale_popup_images=false turns it off; never under skip_rich_media.

## IMAGE_UPSCALE_MODEL

A key of IMAGE_UPSCALE_MODELS, under that filename in bin/ComfyUI/models/upscale_models (downloaded on first
use; without it the stage resizes on the CPU). UltraMix Balanced won over UltraSharp on a real web photo.

## IMAGE_UPSCALE_KEEP_SCALE

The model's 4x output is shrunk to this scale before the final fit: keeps the sharpening, drops invented
detail. None = full scale.

## PHOTO_SHARPEN_MAX_SIDE

"Sharpen photos" also sharpens a photo big enough to skip the upscale (photo_sharpen.py): shrunk to this
long side, then an unsharp mask of this radius / strength.

## INTRO_MIN_SHOT_SECONDS

Shortest an intro photo/shot stays on screen: a {photo:X} cue sooner than this after the last is dropped,
and a scene isn't split into shots shorter than this (the user's pick, 2026-11-04: quick swaps looked rushed).

## DEFAULT_OVERVIEW_VOICE_OVER_INTRO

The overview narration starts on the intro (settings.overview_voice_over_intro): its opening (up to
{start}) plays over the photos, the intro lasting the fade from black + that, within MIN..MAX.

## INTRO_TITLE_FONT_FAMILY

Intro text defaults, in intro px; settings.intro_title_style / intro_subtitle_style override. Also the
place-name caption on attraction clips (DEFAULT_TITLE_STYLE, introclip.py) -- it overrides size/outline/
shadow but not font family or color, so this washi choice carries over there too.
Font family stays "Yu Gothic UI", not a serif: stacked_line_ys()/apply_line_margins() (mirrored in
src/utils/textStyle.ts) space kicker/title/subtitle from each line's nominal font SIZE, assuming a line
height close to that size -- Noto Serif JP's taller CJK line metrics made the title's descenders overlap
the subtitle above/below it. Changing that shared geometry is a separate, riskier fix than this redesign.

## INTRO_LOGO_FILE

White "Powered by" badge bottom-right (this file from assets/image/logo, label outro_logo_title; None = no
badge). px on the 1920x1080 intro.

## DEFAULT_INTRO_STYLE

settings.intro_style: "slideshow" or a silent, text-led style showing settings.intro_lines. Scene 1 = the
most detailed footage, scene 2 = the plainest; every photo move ends on the whole photo, centred (a push-in
crops what sits at its edges). zoom 1.0 = whole frame; pan = centre drift (-1..1); dim = brightness
multiply; sat = saturation; text = the line's look on the timeline.

## INTRO_STILL_DIFF

A clip whose frames at 20% and 80% differ less than this (mean grey, 0-255) is a held photo: it gets the
photo zoom/pan instead of freezing.

## FINALE_OUTPUT_FILENAME

The finale before the outro (videopipeline/finale_step.py, settings.enable_finale): the last stop's photo
fullscreen, shrinking onto its pin, then the camera pulling back to the whole route.

## DEFAULT_OUTRO_STYLE

"scroll" (default): cards three to a row, scrolled credits-style; "grid": the held frame above.
settings.outro_style overrides.

## OUTRO_SCROLL_SPEED_PX

Scroll speed (px/s on the 704-high canvas, scaled, whole px per frame) and the holds at the start and end.
The title stays pinned at the top while the cards scroll away under it; the logo card follows.

## OUTRO_THEMED_FIRST_HOLD_SECONDS

The themed scroll (a project with a hud.json theme, outro_themed.py): one place per screen. The first
hold also covers the 1 s dissolve into the outro. No cap on the length.

## DEFAULT_OUTRO_ROUTE_INFO

With route info the scroll is a timeline: title and trip summary, then one card per leg (photo, name,
start, mode/distance/time chips from route_brief). settings.outro_route_info: false = the grid.

## ATTRACTION_MIN_PHOTO_SECONDS

A photo's credit over its attraction clip (photo_credit.py): a small dark box in a bottom corner, 1080p px.
A {next} cue in attraction narration that leaves a photo less than this on screen is ignored (equal split).

## STREET_VIEW_MAX_OFF_ROUTE_M

Street view waypoints (job_config street_views) as pop-up cards on the leg that passes within this many metres;
a {view} cue's card stays at least / at most this long (street_photos.view_cue_spans).

## SUB_COURSE_LINE_BGR

Overview: after the main course's summary the sub course plays (overview._render_sub_course_part): its line in the
editor's sub course amber (BGR), the main route faded this much toward the bare map, the card's hold. The walk's
length is sub_course_seconds in the storyboard files.

## OUTRO_LOGO_HEIGHT

The end card: every image in assets/image/logo side by side on one white plate (PLATE_COLOR None =
no plates), scaled down to MAX_WIDTH of the frame if needed.

## ENDING_HOLD_SECONDS

[NOTE] [Ending] The last spoken clip (お疲れさまでした) holds its last frame this
much longer at export, then dissolves into the outro card instead of cutting;
the very last clip of the video fades to black, its sound with it.

## TTS_DEVICE

"cpu", "cuda" or "auto"; NAVIVI_TTS_DEVICE overrides (read when the server starts). GPU TTS once drove the card
to ~7.8 GB and hard-shut the PC (HYPERVISOR_ERROR); "cpu" is the safe fallback.

## TTS_MIN_CHUNK_CHARS

Shortest request: a short trailing chunk is merged into the one before (Irodori "coasts" past the end of a
very short request and invents a ghost sentence).

## TTS_STRAY_BURST_ENGINES

Engines whose narration goes through artifacts.remove_stray_bursts (for Irodori's stray "あ"; on Qwen3 it
silenced real syllables).

## TTS_NAME_CHECK

Each take is heard back (name_check.py) and retaken when a spelled-out place name is missing from it; the
fewest-misses take is kept. Needs faster-whisper.

## ALIGN_CUES_TO_VOICE

Cue times are measured by listening to the take (cue_alignment.py, CPU) instead of estimated from
character counts (up to ~5 s off); falls back to the estimate.

## TTS_IRODORI_LEAD_IN

Sent before every Irodori line: a line spoken from a cold start whispered its first word (カツラギ's つ near-silent);
with a pause before it, the first word comes out clear (listening test 2026-11-13). The pause is trimmed off. "" = off.

## TTS_KANJI_FIRST

Kanji-first: send dictionary words in kanji and rely on the name check. Off: Whisper can write the right kanji
for a misread take (慈眼院 said じがんいん), so every dictionary word is spelled out (ジゲン院).

## TTS_EDGE_SILENCE_DB

Each take's own leading/trailing silence (quieter than this dBFS) is cut to this before the join: the server
pads every take, which made the pauses ~0.6 s (2026-11-09: 25.6 s of a 94 s overview was silence).

## TTS_WORD_GAP_SECONDS

Kokoro English: a silence of (min, max) seconds inside a sentence is cut to the 3rd value. It hesitates before a
Japanese name ("stroll along | the Katsuragi no Michi", 0.12-0.23 s); comma pauses (~0.45 s) stay. None: off.

## ATTRACTION_UPSCALE_SHARPEN

Unsharp pass after the attraction clip's upscale. Off (2026-10-22): it sharpened LTX's grain. A light
temporal denoise (ATTRACTION_DENOISE, CPU) runs on generated clips before the upscale instead.

## CAPTION_DEFAULT_SIZE

A translucent dark box, narrow and centred at the bottom, clear of the route clips' card. Mirrored in
src/utils/subtitleLook.ts. Units are libass's 288-line frame (384 wide), not pixels.

## TTS_QUALITY_PRESETS

Irodori steps per preset (settings.tts.quality): on a CPU, steps are the one big cost. Not part of the voice
fingerprint, so finished audio stays valid when the preset changes.

## TTS_CPU_COST

Irodori CPU cost (seconds) for the first estimate of a project: a straight-line fit of measured requests
(Ryzen 5 5600GE); the sampling parts scale with the number of steps.

## TTS_ENGINES

"irodori": natural, clones a voice, slow on a CPU. "qwen3": clones too, ~6.5 s compute per second of audio.
"kokoro": fixed voices, 1-4 s a line. settings.tts.engine picks one (part of the voice fingerprint).

## QWEN3_PORT

Qwen3-TTS 0.6B Base: same voice library as Irodori, ~3 GB of RAM. Measured ~5 s per request + 0.85 s per
character, ~40 s to load once per process.

## QWEN3_DEVICE

"cuda" or "cpu" (NAVIVI_TTS_DEVICE overrides). On cuda: bfloat16, capped to VRAM_FRACTION, CPU fallback, and
each request waits out a hot GPU. This PC has hard-crashed during GPU work. cuda needs the GPU torch build in
bin/Qwen3-TTS (main.py tts_install_qwen3 swaps it in); with the CPU build the server stays on the CPU.

## STREET_PHOTOS_AT_TURNS

[NOTE] [Legs] A Mapillary street photo pops up as a small card at each turn of a walking leg (settings.street_photos_at_turns).
Needs the app-wide Mapillary token; turns without coverage just show no card.

## MUSIC_DUCK_COMPRESSOR

The editor's "Lower under voice" music (ffmpeg sidechaincompress, keyed by the video's own sound): sound over
`threshold` (about -34 dBFS) pushes the music down, about 12 dB under ordinary narration; it comes back over
`release` ms, long enough not to pump between words.
