# Card options: design

Agreed on the planning canvas (board 16, notes q15, q18, q19), 2026-12-18.

## Why

Since step 2a the leg cards are layers, but they still look the way the built-in "Light" look draws them: a white
card with a thick near-black outline, which the user finds cartoonish. The team (videos for older viewers) needs
to change the cards' look without asking for code changes, and a new project should look like the mockups out of
the box.

## What the user decided

- **Factory default is Solid**: white card, soft shadow, no heavy outline, rounded corners.
- **Card looks**: Solid, Glass, Minimal, Bold.
  - Glass: a solid dark card with a see-through feel (a hint of the map shows through), a thin light edge and a
    soft shine along the top. It cannot blur the video behind it (cards are separate alpha layers).
  - Minimal: no box and no border; only the words and the number circle, with a soft text shadow.
  - Bold: today's look with the thick outline, kept so nothing made before changes.
- **Colors**: card color and text color. The number circle keeps its map pin's color.
- **Corners**: Square, Rounded, Pill.
- **Next stop card shows**: the line above ("Next stop"), where you came from, the stop number (each on/off).
- **Text size**: unchanged (step 2a, whole video).
- **Save as my look**: in this step. Saves the current card look so new projects start with it.
- **Subtitles stay clear of cards automatically** in the video (burned-in or overlay subtitles) and in the
  editor preview: a subtitle moves up above a card it would cover, only while that card is on screen.
- **The .srt stays plain**: standard text and timing only, readable by any web player. Styled subtitles exist only
  in the video.

## My calls, accepted by the user

1. One card look per video, not per leg. The Apply to switch still decides position, size and timing.
2. Projects made before this keep Bold until someone picks another look; new projects start Solid.
3. The wave pattern at a card's right edge shows only in Bold.

## Wording (approved)

| English | Japanese |
|---|---|
| Card look | カードの見た目 |
| Solid | スタンダード |
| Glass | ガラス |
| Minimal | 文字だけ |
| Bold | 太枠 |
| Card color | カードの色 |
| Text color | 文字の色 |
| Number circle | 番号の丸 |
| Corners | 角の形 |
| Square / Rounded / Pill | 四角 / 角丸 / 丸 |
| Text size | 文字の大きさ |
| Next stop card shows | 「次の目的地」カードに表示するもの |
| The line above ("Next stop") | 上の見出し（「次の目的地」） |
| Where you came from | 出発した地点 |
| Stop number | 地点の番号 |
| Save as my look | 自分の見た目として保存 |
| Reset to the look | テーマの見た目に戻す |
| Subtitles move above cards on their own. | 字幕はカードに重ならないよう自動で上に移動します。 |

"Corners" and "Bold" already exist in the catalogs with other meanings (角の数, 太字): the new ones need their own
message context.

## Approaches

- **A. CSS variants inside the existing card templates (chosen).** The look record goes into every template's
  data; the shared frame macro and the few cards that draw their own box read it. Redraw stays the step 2a
  `redraw_cards` path (seconds, no map render). Small, and themes and user styles keep working.
- B. New style files per look (`next/solid.html` …) for every card: four times the templates to keep in step.
- C. Draw the cards in the app with CSS: fast preview, but drifts from the real video.

## Not in this step

The New project window's Look section (board 15) and the map editor's Look tab (board 17) reuse this panel later.
Per-leg looks, a route color per leg, camera motion per stop.
