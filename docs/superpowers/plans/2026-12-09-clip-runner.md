# Clip runner: scenes hand finished clips to the timeline

> Scope only, 2026-12-09. Nothing here is built. It is step 1 of the "blank app" order in `docs/ADDON_PLAN.md` §11 and the
> advisor notes of that day: runner first, then split the shared route render, then phases derived from scenes, then banners.

## Goal

A scene returns **complete `Clip`s** (video, narration, offset, captions, texts, fade). A runner puts them end to end in the
storyboard's order and calls `build_timeline_from_clips`. No file-name parsing decides order or narration any more, so a scene
that did not come from the built-in code can make its own clips.

**Done when:** `timeline.json` from the runner is byte-identical to today's on every fixture below, and
`build_timeline`'s name-based adapter is gone (or only a thin test wrapper).

## Where it stands

- `build_timeline_from_clips(clips, ...)` exists and works (Phase 3.1). Scenes return `Clip`s (3.2–3.5), but only `path`, `kind`
  and a probed `duration` are filled in, and `pipeline.py` turns them back into bare paths.
- `build_timeline(...)` (22 parameters) then re-derives everything from names and sidecars:

| What | Where today | How it is found |
|---|---|---|
| Play order | `_group_route_clips`, `_attractions_by_waypoint`, `_order_clips`, `_in_scene_order` | `02_waypoint_NN`, `_contN`, `04_attraction_NN`, `_pieces.json` targets |
| A leg's / attraction's narration and captions | `_ClipAudio.for_leg` / `for_attraction` | index from the file name, `leg_narration_splits` keyed by padded stem |
| Offset, finale voice, footage sound, place label, credits | `_TrackBuilder` | sidecars beside the clip |
| Dissolves | `_apply_fades` | file names (`intro`, `outro`, `finale`, `endview.json` beside a leg) |
| Overview voice over the intro | `_voice_over_intro_cues`, `overview_voice_start` | two clips share one voice |

## Design

1. **Narration data goes on the note board**, not through 22 parameters: `ctx.shared["narration"]` holds what stages 2–3
   already produce (audio paths, subtitle paths, attraction audio/subtitles, voice placement, `leg_narration_splits`).
   The phases stay where they are (voice, photos, attractions, route render); only how clips are assembled changes.
2. **Each scene builds its own clips**, moving existing code, not rewriting it:
   - `LegsScene`: the legs *and their attraction clips* in travel order (the `_order_clips` logic), the leg narration padding
     (`compute_leg_narration_splits`) and each leg clip's audio/captions/offset. It owns attractions because they sit beside legs.
   - `OverviewScene` / `IntroScene`: their voice parts. The overview voice that starts on the intro uses
     `ScenePlan.narration_starts_in_previous` (field already exists, nothing sets it); the cue split
     (`_voice_over_intro_cues`) becomes a small step between the two clips.
   - `OutroScene` / `FinaleScene`: texts (the outro title, `trim_end`), finale voice.
3. **The runner** (`videopipeline/runner.py`): for each scene in `run.scenes`, `run_scene` → clips; concatenate; apply the two
   cross-scene dissolves from `Clip.scene` tags instead of file names (intro→overview, anything→outro unless the finale is
   right before it); the leg↔leg `endview.json` dissolve is decided inside `LegsScene`; call `build_timeline_from_clips`.
4. **Sub course** keeps merging into the finished file (`append_sub_course`). Moving it into clips is not needed for add-on scenes.
5. **Compatibility:** keep `build_timeline` working until the runner is proven equal on all fixtures, then migrate the 9 test
   files that call it and delete the adapter.

## Slices (each ends with the full suite green and the timeline comparison clean)

| # | Slice | Size | Guard |
|---|---|---|---|
| 0 | **Timeline comparison fixtures** (below) | small–medium | the old path's output, saved |
| 1 | Add `scene` / leg number / piece target to `Clip` where the runner needs them; no behaviour change | small | slice 0 |
| 2 | `LegsScene` returns complete clips (order, narration, offset, captions, attraction placement); a test builds the same timeline both ways | **large** | slice 0 |
| 3 | Intro, overview, outro, finale return complete clips, including the voice-over-intro split | medium | slice 0 |
| 4 | Runner + cross-scene dissolves; `_finish_timeline` switches to it | medium | slice 0 + full suite |
| 5 | Migrate tests off `build_timeline`, delete the adapter and `_ClipAudio` / `_TrackBuilder` name logic | medium | suite |

Slices 2 and 3 can each be done leg-by-leg with the old and new paths run side by side and compared.

## Slice 0: the guard

**Built 2026-12-09 (uncommitted):** `tests/test_timeline_fixtures.py` + `tests/golden/timeline_{plain,pieces,attractions,ending,reordered}.json`,
stable over repeated and parallel runs. Each fixture was checked to hit what it names (narration offsets, padded piece, the leg-to-leg
dissolve, the skipped stop-by, credits and place label, voice over the intro, finale narration, outro title, reordered scenes).

The advisor asked for a timeline-level comparison before this starts. It is cheaper than the frame guard: the runner changes
how `timeline.json` is built, not any pixels, so a JSON compare is exact. (The frame guard's gaps for finale, outro and
attraction clips matter later, for the shared-render split, not here.)

Build 5 made-up projects in a temp folder (empty `.mp4`/`.wav`/`.srt` stand-ins, `_duration` and `read_audio_offset` patched as
`tests/test_timeline_order.py` already does), run today's `build_timeline`, and save `timeline.json`:

1. plain: start, 2 stops, no extras
2. a leg cut into `_contN` pieces by a connected stop-by, with a pad
3. attractions (several photos), a skipped stop-by, a return stop with the `endview.json` dissolve
4. intro + overview voice over the intro + finale + outro (title, `trim_end`, finale narration)
5. a project whose `scenes` list reorders the video (finale after outro, sub course last)

Store them next to the existing golden `timeline.json`. Any difference stops the work; per CLAUDE.md a golden is not updated
without asking.

## Risks

- **Narration across scenes** (overview voice on the intro) is the one place two scenes share a voice. If it does not fit
  `narration_starts_in_previous`, stop and ask rather than add a second mechanism.
- **Hidden name logic** in fixes made over time (`_piece_target`, `_unvisited_stopbys`, the `_cont` padding stem). Slice 0
  fixture 2 and 3 exist to flush these out; add a fixture for any case that turns up.
- **The 22-parameter adapter has 9 test files** on it. Keep it until slice 5 or the diff gets unreadable.
- Does not touch rendering, so frame hashes should not move at all. If one does, something was wrong.

## Not in scope

Splitting the shared overview/legs render, deriving phases from the scene list, a banner spec, templates, loading a scene from
a user folder (the loader is single-file, and a scene's `use` id `navivi.legs` is not a valid add-on id `legs` yet).

## Decisions (answered 2026-12-09: "go with your recommendations")

1. Remove `build_timeline` after slice 5 and rewrite its tests to call the runner.
2. `timeline.json` stays byte-identical, key order included.
3. Map scene ids (`navivi.legs`) to add-on ids (`legs`) when user-folder scenes load, not before.

## Slice 1, as built

The fields planned for slice 1 turned out not to be needed: `Clip.scene` already exists, and the leg number and piece target
only matter inside the Legs scene, which orders its own legs and attractions in slice 2. Slice 1 became: **every built-in scene
tags its clips with its scene id** (`scenes._clips(..., scene)`; attraction clips carry the legs scene, as `timeline_step._scene_of`
has them). Output is unchanged; a test pins the tag to what `_scene_of` reads from the file name, so the runner can switch from
names to tags later without a surprise.

## Slices 2 and 3, as built

- `timeline_step.legs_clips` (slice 2) and `timeline_step.scene_clips` (slice 3) build the scenes' finished `Clip`s with the
  same `_TrackBuilder` as `build_timeline`, from one `narration` dict on the note board (`ctx.shared["narration"]`; keys listed
  in `legs_clips`). The scenes use them when the dict is there and return bare clips when it is not, so the pipeline is unchanged
  until slice 4. Every fixture checks each scene's clips against the matching tracks of `build_timeline`'s `timeline.json`.
- The overview voice that starts on the intro fit `ScenePlan.narration_starts_in_previous` (set by `OverviewScene.plan`): both
  scenes read the same voice start, overview voice files and the intro's path and each takes the captions that fall in its clip.
  No second mechanism was needed.
- **For the runner (slice 4):** the dissolves into the next scene (intro to overview, anything to the outro unless the finale is
  right before it) are the runner's. `scene_clips` assumes an outro has a clip before it; an outro listed first has no `fade_in` on its
  title box in today's output (`timeline_outro_first.json`), so the runner must clear it there.
- Known tiny difference: the leg-to-leg dissolve is decided inside the legs scene, so a last leg followed by another scene's clip
  is never dissolved by it (the old loop could, if an `endview.json` sat beside the last leg, which the renderer does not write).

## Slice 4, as built

- `runner.py` assembles: `in_order` (the clips of the scenes in the scene list's order), `assemble` (the dissolves between scenes
  from the `scene` tags, which overwrite the leg dissolves where a scene ends; an outro first gets its title box's `fade_in`
  cleared), and `build` (calls `build_timeline_from_clips`). It renders nothing.
- `pipeline._narration` makes one narration dict after the voice is placed. `LegsScene` computes the leg narration splits itself
  before it makes the legs' clips. `_finish_timeline` adds the intro, outro and finale clips and writes timeline.json through the runner.
- `build_timeline` is no longer called by the pipeline; it stays for the tests until slice 5.
- Fixtures: the assembled timeline must equal `build_timeline`'s output for all six projects (scene tags aside). Mutation checks:
  dropping the ending dissolve or the outro-first clear fails the fixtures.
- Shortcuts: the intro, outro and finale clips are made with `scene_clips` in the finish step, not through their scenes, because
  their texts are only known there. `video_paths` in the pipeline result is now in play order.

## Slice 5, as built (narrowed)

- `build_timeline` and its 22-parameter wrapper are deleted. The sub course's timeline is `legs_clips` + `build_timeline_from_clips`.
- The nine test files call `tests/timeline_helpers.timeline_of`, which takes the old arguments, classifies the files by name and
  calls the scene functions and the runner. The golden timelines are unchanged.
- Deleted with the old path: `_order_clips`, `_in_scene_order`, `_apply_fades`, `_scene_of`.
- Still name-based (the remaining shortcut): `legs_clips` finds legs and attractions by file name (`_group_route_clips`,
  `_legs_sequence`, `_attractions_by_waypoint`). Removing that needs the legs scene to get its order without names: a later slice.

## Slice 6, as built (option A: no forced re-render)

- **6a:** the legs plan is a list of `_Step` records (`timeline_step._legs_sequence`): kind, source, burned path, index (leg
  number or waypoint) and whether the leg dissolves into the next. The track builder, the narration lookup, the place card, the
  photo credits and the dissolves take the index from the plan, not from the file name. Output unchanged.
- **6b:** `route2vdo._write_piece_plan` records the leg number in `_pieces.json`. `leg_pieces.piece_manifest` / `piece_entry` /
  `piece_leg` read that data; the legs plan and `compute_leg_narration_splits` use it first. A plan without `leg` (an older
  render) is read by file name as before. No `LEG_RENDER_VERSION` bump: a leg gets the new plan the next time it renders.
- **Still name-based** (a later slice, or never): an attraction's waypoint index (`04_attraction_NN_`, `_ATTRACTION_RE`); the
  `endview.json` / `nofade` sidecars of a leg (`_dissolves_into_next`); `01_overview.mp4` (`_OVERVIEW_FILENAME`) and the
  intro / finale / outro file names; the fallback for older plans (`_RESIDENTIAL_LEG_RE`); and outside the legs path,
  `finale_step` and `render_checkpoint`.

