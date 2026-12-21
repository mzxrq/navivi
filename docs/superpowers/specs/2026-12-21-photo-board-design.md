# Photo board (step 2c-1): the scrapbook outro as layers

Canvas board 19 and note q20 are the agreed picture. Decisions, all the user's (2026-12-21):

- The map stays in Python; graphics become a page with a GSAP timeline. The render seeks the timeline to each
  frame's time; the editor plays the same page live, so the preview is the video.
- Presets first; free keyframing later (keep the data model open for it).
- The scrapbook outro becomes a normal clip, **Photo board**: usable at the end, or after the opening as an
  overview (the project's scene list already allows any order but intro→overview and sub-course last).
- Layers: Title, Photos, Footprint trails, Totals stamp, Powered by. No closing words.
- All timing in seconds: Starts, Duration, One after another (the gap, for Photos and Footprint trails).
- Settings words: Animation in / Animation out. Presets: Fade, Slide up, Pop, Drop, Draw on, Stamp.
- Powered by is a layer with the project's logos. Place: Footer (small, along the bottom for the whole clip,
  like a credits line) or Center (today's end card).

## How (my calls; say if wrong)

1. **Same look as today.** Python keeps drawing every piece as a picture with today's code (`outrocard._scrapbook_base`,
   `_polaroid`, `_stamp`, `_footsteps`, `_logo_plate`). The page only places and moves those pictures. No new card
   design, so nothing your team made looks different; only the motion becomes editable.
2. **Title stays on the text track** in this step (it is already an editable text item with its own fade); the
   Layers panel lists it and opens it there. Moving it into the board can come with 2c-2.
3. **Existing projects keep Center** for Powered by (today's end card with the closing doors); new projects start
   with Footer. Same rule as the card look (Bold kept, Solid new).
4. **Today's timing is the default:** Photos Pop 0.35 s from 0.3 s, Footprint trails Draw on 0.55 s per walk,
   Totals stamp Stamp 0.25 s, hold 2.0 s (`outrocard._SCRAPBOOK_*`, `tuning.OUTRO_SCRAPBOOK_*`). With no
   settings saved, the clip's timing matches today's.
5. **GSAP** (npm `gsap`, free license; the only exclusion is building a rival to Webflow's site builder) is a new
   library: it needs the user's yes before Task 2. One pinned version, used by the app and by the render page.
6. A layer change re-renders only the Photo board clip (no map, no voice).

## Not in this step

Free keyframing, "describe it" (Ollama), the Finale's layers, the overview (2c-2), other outro styles (scroll, grid).
