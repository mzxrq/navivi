import { expect, it } from "vitest";
import { emptyTimeline, timelineFromEditorState, toManifest, type Overlay, type Segment, type Sound, type TextClip, type TimelineData } from "../../../src/features/editor/model";

const seg = (id: string): Segment => ({ id, label: id, kind: "route", video: `${id}.mp4`, videoDuration: 20, trimIn: 0, trimOut: 20, fadeIntoNext: 0 });
const still: Overlay = { id: "o", segmentId: "b", start: 2, end: 10, kind: "image", path: "o.png", x: 100, y: 200, width: 400, height: 100 };
const title: TextClip = { id: "t", segmentId: "b", start: 2, end: 10, title: { text: "Cave" }, subtitle: { text: "" }, position: "top", align: "left", margin_h: 80 };
const song: Sound = { id: "m", path: "m.mp3", label: "m", track: -2, role: "music", start: 5, trimIn: 2, length: 20, duration: 60, volume: 0.4 };
const keys = { position: [{ t: 0, v: [1, 2] }] };
const film = (over: Partial<TimelineData>): TimelineData => ({ ...emptyTimeline(), segments: [seg("a"), seg("b")], ...over });

it("the export gets what moves, and nothing new for what does not", () => {
  const plain = toManifest("p", film({ overlays: [still], texts: [title], sounds: [song, { ...song, id: "n", role: undefined, track: 0, start: 1 }] })) as any;
  for (const x of [plain.overlays[0], plain.texts[0], plain.music[0], plain.sounds[0]]) for (const k of ["keys", "rest", "anchor", "rotation", "volumeKeys"]) expect(x).not.toHaveProperty(k);

  const volume = { volume: [{ t: 4, v: [0.4], ease: "steady" as const }, { t: 6, v: [0] }] };
  const t = film({ overlays: [{ ...still, keys, rotation: 20 }], texts: [{ ...title, rest: { size: [2] } }], sounds: [{ ...song, keys: volume }, { ...song, id: "n", role: undefined, track: 0, start: 1, speed: 2, keys: volume }] });
  const moving = toManifest("p", t) as any;
  expect(moving.overlays[0]).toMatchObject({ keys, rotation: 20, start: 22, end: 30 });
  expect(moving.texts[0]).toMatchObject({ rest: { size: [2] }, anchor: [80, expect.any(Number)] });
  expect(moving.music[0].volumeKeys).toEqual([{ t: 7, v: [0.4], ease: "steady" }, { t: 9, v: [0] }]);
  expect(moving.sounds[0].volumeKeys).toEqual([{ t: 2, v: [0.4], ease: "steady" }, { t: 3, v: [0] }]);
  expect(timelineFromEditorState(moving)).toEqual(t); // and the project opens with all of it
});
