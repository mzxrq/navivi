# Add-on Phase 7: move the built-ins into bundled add-ons

Status: **plan only, nothing built.** Follows `docs/ADDON_PLAN.md` (phases 0 to 6 done). Facts below were read from the code on 2026-12-09.

## Goal (decided 2026-12-09)
**Cleaner code, everything still ships.** Each feature lives behind an add-on interface, but the installer carries every built-in and a first run looks exactly as it does today. Nothing becomes an optional download, so the "needs add-on" states and an installer split are out of scope.

## What the code does today
| Fact | Where |
|---|---|
| `services/addons/builtin/` holds 8 add-ons: voices `irodori`, `kokoro`, `qwen3`; scene `legs`; components `compass-dial`, `elevation-chart`, `hud-icon`, `progress-bar`. No clip effects, themes, card styles or storyboards. | `ls builtin` |
| Built-ins skip the `enabled.json` gate; a user folder may replace a built-in only if it runs no code. | `loader.py:37-39`, `registry.py:32` |
| Themes and card styles are files in `hudtheme/designs`; storyboards are `vdoprocessing/storyboards/*.json`. They are data but not add-on folders. | tree |
| Clip presets are dispatched by hardcoded names (`STILL_PRESET`, `ATTRACTION_JUMP_CUT_PRESETS`, `ATTRACTION_LTX_PRESETS`) plus `is_addon(pan)` for `addon:<id>`. | `img2vdo.py:445-450,880-893` |
| Overview styles: `overview_style()` still switches on `tuning.OVERVIEW_STYLES = (walk, course, map)`; the registry holds built-ins only, third-party styles are not loaded. | `overview_script.py:55`, `overview_style.py:6` |
| Kinds `importer` and `script-writer` are accepted in `KINDS` but nothing consumes them; third-party `scene` add-ons are not loadable. | `manifest.py:14`, `docs/addons/README.md` |

## Rules for every phase
1. **Old projects keep working.** Presets and styles are stored as plain ids (`"parallax"`, `"walk"`) or `addon:<id>`. A moved built-in keeps its id, or gets an alias in the registry.
2. **Cache keys do not change.** They contain `renderVersion` and the preset key (`"c3"` for the CPU clip). A move must not invalidate renders already on disk.
3. **The installer still bundles every built-in.** Moving code does not mean a download, and no feature may depend on a user installing something.
4. **Frames must match.** Before moving anything that renders, run the framediff and golden comparison. A golden that needs updating: stop and ask.
5. `PIPELINE_STAGES` stays 7 (`tests/test_pipeline_stages.py`). A new sidecar mode goes in `UTILITY_MODES` (`commands/python.rs`) and needs a Rust rebuild.
6. Port a built-in to each interface before publishing the interface (Risks table in ADDON_PLAN).

## Phases, in the order to do them
| # | Move | Kind exists | Effort | Risk to old projects | Verdict |
|---|---|---|---|---|---|
| 7.0 | Safety net: framediff baseline of the current build (done); alias table deferred to 7.2 | n/a | S | none | **done** |
| 7.1 | Themes, card styles, storyboards into built-in add-on folders (data, no code) | yes | M | low: ids kept, precedence `Addons/` > `Styles` > built-in unchanged | do |
| 7.2 | Clip effects: CPU parallax, still, jump cut, LTX, Wan/ComfyUI as `clip-effect` add-ons | yes | L | **medium-high**: cache keys, GPU output, golden frames | do after 7.0 proves frames equal |
| 7.3 | TTS: voices are already add-ons; move each engine's `*_setup.py` and `*_server.py` into its folder | yes | M | low-medium: `tuning.TTS_ENGINES` order is pinned by `tests/test_tts_engines.py:213` | do |
| 7.4 | New kinds `importer` (gpsparser, gpsbabel) and `script-writer` (Ollama): design each by porting the built-in | no, new | M each | low: additive | do after 7.3 |
| 7.5 | ~~Optional features as installs~~ **dropped** by the decision above. Street photos, heatmap, upscaling and furigana stay in the core; tidy them behind a module boundary only if 7.1 to 7.4 show a need | n/a | n/a | n/a | not planned |
| 7.6 | Overview styles and scenes loadable from third parties | yes | L | n/a | defer: needs a security design |

Frontend lists still hardcoded and to wire during 7.1 to 7.4: the script editor's cue list (ADDON_PLAN 4.4) and settings forms for kinds other than voice (5.2).

## 7.0 result (2026-12-09, on `main` at `9c106a0e`)
- **Frame baseline taken and stable.** `tests/framediff.py` rendered 7 scenarios twice (overview walk / map / course / course themed, three leg runs, about 38,000 frame hashes) and `framediff_compare.py` reported "videos unchanged: 7 scenarios match". Baseline file: `.agents/scratch/framediff/main-a.json` (local, not in git). Before 7.1 or 7.2 run the tool on the changed tree and compare against it, from a checkout of the same commit.
- **Gap: framediff has no clip-effect scenario.** Overviews and legs only. Attraction clips are pinned today by `tests/test_clip_characterization.py` (`golden/clip_keys.json` for cache keys, `golden/clip_dispatch_*.json` for which generator runs). 7.2 must add a clip scenario with real output first (CPU parallax and still are cheap; Wan/LTX need the GPU).
- **Alias table: contract only, no code yet.** An alias must be applied where a preset is dispatched, never where the cache key is made (`_clip_key` hashes the preset; resolving `panright` to `addon:<id>` before keying would change every key). Add the table in 7.2, when the first preset actually moves, so it has a user.

## Not checked
How much of `img2vdo.py` (4,685 lines across its siblings) is effect code versus shared code; the size of the installer; whether any hosted project template depends on a built-in id.
