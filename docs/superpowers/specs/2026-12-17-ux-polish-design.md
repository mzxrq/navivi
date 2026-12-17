# Step 1 of the UX plan: quick polish

Agreed with the user on the planning canvas "Navivi UX plan" (board 4, with their own wording), 2026-12-17.

## Why

The team that makes the videos reads engineer words ("Generate Assets", "Rendering & Synthesis", clip file names) and
cannot tell projects apart on the start screen. Step 1 is the cheap, safe part of a larger plan; it does not change
how the video looks (that is step 2, "layers, not baked").

## Goals

1. **Plain words**, in English and Japanese:

   | Now | New |
   |---|---|
   | Project Manager | Projects |
   | Select a recent route or create a new workspace to begin | Open a project or start a new one |
   | Open File... | Open project... |
   | Generate Assets (sidebar button, assistant note, online AI notice) | Create video |
   | Generating Assets... | Creating video... |
   | Generating Assets (Quick Export Mode)... | Quickly creating video... |
   | Build Assets · Rendering & Synthesis | Build · voice, clips and map |
   | Review Assets · Check Audio & Video | Review · listen and watch each part |
   | Review Assets (on-hold pill button) | Review |
   | Export · Auto-stitched Video | Export · one finished video |
   | Pipeline Log | Details |

2. **Timeline clips show what they are**, not their file name: `02_waypoint_01_三段壁` → "Walk to 三段壁",
   `04_attraction_01_三段壁` → "三段壁", the overview → "Course overview", the intro → "Intro". Display only: the
   stored `label` stays the file stem, because re-render matching and kind detection read it. A label the user renamed
   in the Inspector is shown as they typed it. The stop-name parsing moves out of `chapters.ts` into one helper both use.

3. **Project cards** keep the picture they already show (`thumbnail.png`) and gain a line: "6 stops · 20 MB" next to
   when it was opened. Stop count comes from the `job_config.json` the scan already reads; size from a new Rust command
   `folder_size` (walks the project folder, skips nothing, returns bytes).

4. **One settings home, clearer**: the settings window already holds everything, but the open project's seven groups
   hide behind a "Project" tab with a second row of small tabs. The left menu lists them directly under a heading
   "This video" (Video, Route and map, Pace and camera, Photos and cards, Overview and outro, Voice and subtitles,
   Page layout), and the app's tabs under "Navivi". Opening settings on "project" (sidebar corner button, File menu,
   other callers) lands on the first group.

## Non-goals

- Distance on project cards: no stored total; adding one means summing cached route geometry. Left for later.
- Renaming the seven group names to the canvas mock's words (they were illustrative).
- Any change to the rendered video.

## Approaches considered

- Size by walking the folder in the frontend with plugin-fs `stat`: no Rust rebuild, but the permission could not be
  confirmed without the real app. Chosen instead: a Rust command, testable with `cargo test`, needs one rebuild.
- Rewriting the stored clip `label`: would break re-render matching. Chosen: change the display only.

## Checks

`npm run typecheck`, `npm test` (a test for the clip-name helper), `cargo test` (a test for `folder_size`),
`npm run extract && npm run compile` with the Japanese carried over, and screenshots of the four places in the harness.
Not verifiable here: the real Tauri app (the `folder_size` command and the settings window in the running app).
