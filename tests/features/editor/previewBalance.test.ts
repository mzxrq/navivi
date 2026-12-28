import { expect, it } from "vitest";
import { besideVoices } from "../../../src/features/editor/soundPlayer";
import type { HeardSound } from "../../../src/features/editor/model";

const voice = (over: object = {}) => ({ id: "v", path: "v.wav", label: "", track: -1, role: "voice", trimIn: 0, length: 6, duration: 6, volume: 1, globalStart: 10, ...over }) as HeardSound;
const song = { id: "m", path: "m.mp3", label: "", track: -2, role: "music", trimIn: 0, length: 60, duration: 60, volume: 0.5, globalStart: 0, duck: true } as HeardSound;
const sound = { ...song, id: "s", role: undefined, track: 0, duck: undefined } as HeardSound;

it("music that lowers under a voice does so while it is heard, as in the export, and comes back in a second", () => {
  const at = (time: number, v = voice()) => besideVoices(song, [song, v], time);
  expect([at(9), at(12), at(16.5), at(18)]).toEqual([1, 0.13, expect.closeTo(0.565, 2), 1]);
  expect(at(12, voice({ volume: 0.6 }))).toBeCloseTo(0.2, 2); // measured: 0.19 to 0.22
  expect(at(12, voice({ volume: 0 }))).toBe(1);
  expect(besideVoices({ ...song, duck: false }, [song, voice()], 12)).toBe(1);
  expect(besideVoices(sound, [sound, voice()], 12)).toBe(1);
});

it("comes back in a long pause between two sentences", () => {
  const v = voice({ sentences: [{ text: "a", start: 0, end: 1 }, { text: "b", start: 4, end: 6 }] });
  expect([10.5, 13, 15].map((time) => besideVoices(song, [song, v], time))).toEqual([0.13, 1, 0.13]);
});

it("under a voice louder than the preview can play, the others are lower by as much; voices are not", () => {
  const loud = voice({ volume: 1.5 });
  expect(besideVoices(sound, [sound, loud], 12)).toBeCloseTo(1 / 1.5, 3);
  expect(besideVoices(loud, [sound, loud], 12)).toBe(1);
  expect(besideVoices(sound, [sound, loud], 17)).toBe(1);
});
