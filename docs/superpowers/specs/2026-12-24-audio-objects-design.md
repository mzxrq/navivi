# Audio as its own object

2026-12-24. Status: approved by the user, 2026-12-24. Boards 22 and 22b show how it looks.

## Why

The team wants to handle audio directly: start a voice a little earlier, move one sentence, see and move the sound of an
added mp4, use more than one song. Today they can't, because a voice is a property of its video clip.

Today audio is stored in four ways (`src/features/editor/model.ts`):

| Audio | Stored as |
|---|---|
| Narration | fields on `Segment`: `audio`, `audioOffset`, `audioStart`, `volume`, `muted`... |
| An mp4's own sound | `Segment.extraAudio`, `extraVolume` |
| Added sounds | `Sound`, already its own object |
| Music | one `MusicBed` for the whole video, cut into `parts` |

## Goals

- One kind of audio object, with the same tools for all four.
- A selected audio object looks selected. A voice can be selected as a whole or one sentence at a time.
- A voice stays with its clip until someone unlinks it.
- An existing project sounds the same after it is converted.

Not in this step: pitch or speed of single words; fades, noise reduction and Magic cut (the editing tools step adds them to
this object); keyframes on volume.

A failure even if it works: the voices drift from the pictures after an ordinary edit, or someone loses a voice they had placed.

## Approaches

- **A. Separate objects with a link (chosen by the user, 2026-12-24).** Moving a clip moves its audio. Unlinked audio is free.
- B. Always free. Simplest, but every clip move means realigning all later voices by hand.
- C. Audio stays in the clip and only looks separate. Quickest, but keeps one voice per clip and the other limits.

## The object

`Sound` grows into it; the editor already moves, splits, duplicates and exports `Sound`.

- `role`: `voice`, `clip` (an mp4's own sound), `music` or `sound`. It decides the lane and whether music dips under it.
- `start`, `trimIn`, `length`, `volume`, `muted`.
- `link` (optional): the clip and the seconds from that clip's start. May be negative. Linked audio has no time of its own.
- `voice` (optional): which voice it belongs to and which sentence it is.

A voice is a group of these, one per sentence, all playing parts of the **same finished file**. Nothing is re-encoded, and a
voice nobody has touched sounds exactly as before.

## Behaviour

**Moving**
- Moving audio never moves or stretches a video clip. It may start before its clip and run past the clip's end.
- Linked audio follows its clip when the clip is moved, or when clips before it change length.
- Sentences never overlap: a dragged sentence stops at the next one. (User, 2026-12-23.)
- A subtitle follows its sentence, unless that subtitle was unlinked. (User, 2026-12-23.)
- Typed times are exact to 0.01 s. Split and Razor cut inside a sentence too.

**Clip length**
- A new voice sets the length of its linked clip, as today (the voice plus 0.5 s).
- Once the user changes that length, or moves or unlinks the voice, the clip keeps its length.

**Regenerating a voice**
- Position, volume, mute and link stay. If only some sentences were voiced again, the others are untouched.
- If the number of sentences changed, sentences with the same text keep their place and new ones follow the one before.
- If a longer voice now reaches the next voice, both stay where they are and the overlap is marked red. Nothing moves by itself.

**Deleting a clip** (user, 2026-12-24)
- If audio is linked to it, a dialog asks: delete both, delete the clip only, or cancel.
- Several clips at once: one question for all of them.
- Kept audio becomes unlinked and stays at the same second of the video, together with its subtitles.
- Unlinked audio is never deleted with a clip, so nothing is asked.
- One undo brings everything back.
- Deleting the voice alone leaves the clip and its length as they are.
- A stop deleted on the map takes its clip and linked audio away without a question, as today. Unlinked audio stays.

**Added videos**
- An added mp4 with sound gets a linked `clip` object on the Added audio lane, when it is inserted **and** when it replaces a
  clip. Today a replacing video loses its sound. The narration is not touched.

**Music**
- Several songs, each with its own start and length. Music added from the toolbar still covers the whole video and keeps
  covering it when the video gets longer, until someone changes its start or end.

## Files and old projects

- Python keeps writing `timeline.json` as it does now. The editor turns it into objects when it reads it.
- The editor sends the export all audio in one list, with times. The exporter can already mix such a list; music keeps its
  own path because it dips under the voices.
- `timeline.json` files made before this still export, and so does a full render without the editor.
- An old project is converted when opened, after a version is saved, so Versions can bring the old state back. A saved project
  is no longer fully readable by an older Navivi: **the whole team has to update together.**
- Sentence starts: new voices store them, because Navivi knows them while joining the sentences. For existing voices they are
  found from the pauses. If the number found doesn't match the script, the voice stays one piece, and it can still be moved, and cut with Razor.

## Wording

| English | Japanese |
|---|---|
| Delete the audio too? | 音声も削除しますか？ |
| This clip has audio linked to it. | このクリップには音声がリンクされています。 |
| Delete both | 両方削除 |
| Delete the clip only | クリップだけ削除 |
| Cancel | キャンセル (exists) |

Added audio is 追加した音声 and Whole video is 動画全体 (proposed 2026-12-24). The rest was approved with board 22.

## Order

After live timeline part 4, before the editing tools. Two pull requests:

1. **The object.** Audio leaves the clip: linking, conversion, preview, export, the delete question, a visible selection, mp4 sound.
2. **Sentences and songs.** Voices split into sentences, single sentences moved, several songs.

About 100 places in the editor read the old fields, most of them in `model.ts`, so the first one is the larger and riskier.

## How we know it works

- A converted copy of a finished project exports with the same sound as before, compared sample by sample.
- Tests for each rule above, above all: reordering, splitting and deleting clips with linked, unlinked and kept audio, and a
  voice that arrives while something is being dragged.
- Listening to one export by hand. No test can judge whether a moved sentence sounds natural.

## My calls, for you to check

1. A longer remade voice that reaches the next one is marked red; nothing is pushed away.
2. The question also covers an added mp4's own sound, so it says "audio", not "voice".
3. No "don't ask again" box. Undo is there, and the question only appears when there is linked audio.
4. Kept audio becomes unlinked.
