# services/localization/subtitle.py

Notes moved out of `services/localization/subtitle.py`, by the name they explain (first line numbers as of the move).

## module

Subtitle Service (subtitle.py)
---------------------------------------------------------------------------
Builds sound-synchronized subtitle cues (.srt) from TTS narration text and
its already-computed pause/duration analysis (see tts.AudioProcessor).
Standalone, reusable — no dependency on VideoEditor/JobConfig/ComfyUI.
---------------------------------------------------------------------------

## SubtitleStyle

Maps to libass's `force_style` override syntax for the FFmpeg
`subtitles` filter. Color fields use ASS's native &HAABBGGRR hex format
(note: BLUE-GREEN-RED order, NOT RGB — a common gotcha).

Quick reference for common colors (AA=00 fully opaque, FF fully
transparent):
  White:  &H00FFFFFF   Black:  &H00000000
  Yellow: &H0000FFFF   Red:    &H000000FF

## SubtitleStyle.alignment

[HACK] [Subtitle] FFmpeg's `subtitles` filter converts .srt to an old-style SSA
script (v4.00, not v4.00+/ASS), so this uses OLD SSA \a numbering, NOT the modern
ASS \an numpad convention most references describe — they only agree on the
bottom row: bottom 1/2/3, top 5/6/7 (ASS numpad would be 7/8/9), middle
9/10/11 (ASS numpad would be 4/5/6). Verified empirically: introclip.py's
centered title needed 10, not 5, to actually land center-screen.

## SpeakingTimelineMapper

Maps a budget of pure speaking-time (excluding silent pauses) onto the
real wall-clock timeline of an audio clip.

TTS speech rate is roughly constant per character for a fixed voice,
but `pauses` means the clip isn't a uniform speaking stream. Naively
dividing total_duration evenly across clauses can place subtitle text
inside a silence. Instead we build the complementary SPEAKING intervals
(gaps between pauses) and walk clause-duration requests across only
those intervals.

## SpeakingTimelineMapper.allocate

Walks requested speaking-time spans (one per clause) across the
speaking intervals in order, returning (start, end) on the REAL
timeline with pauses automatically skipped.

Two-pointer merge: O(c + p), c = clauses, p = pauses — each
speaking interval and each clause span is advanced past at most
once; no nested loop over the cross product.

## _pause_alignment_table

The DP table of align_to_pauses: the cheapest cost of fitting the first k clauses ending at node b,
and where that came from (clause count, node).

## align_to_pauses

Places clause boundaries in the voice's real pauses, choosing the pauses whose
spans best match each clause's spoken length (DP over clause count x pause).
Clauses with no pause between them share a span by weight. None if it can't fit.

## SubtitleBuilder.build.(line 310: `if mapper.total_speaking_time <= 0:`)

[NOTE] [Subtitle] Falls back to even per-clause division when the mapper finds no non-pause
(speaking) intervals at all, avoiding a divide-by-zero in the char-proportional allocation below.

## SubtitleBuilder.build.per_clause

Degenerate case (entirely silent clip) — even fallback
instead of a division by zero.

## caption_style

The look of burned-in captions: font, size, text colour and box colour come from the project's
settings (`subtitle_*`), the box shape and position from tuning.CAPTION_*. `settings` can be the
project's settings or the `subtitle_style` block the editor writes into timeline.json; anything
missing falls back to the defaults. In box mode libass fills the box with the OUTLINE colour, which
is why `subtitle_outline_color` is the box colour here.
