import { expect, it, vi } from "vitest";
import { soundPlayer } from "../../../src/features/editor/soundPlayer";
import type { HeardSound, PlacedSound } from "../../../src/features/editor/model";

const sound = (id: string, globalStart: number, over: Partial<PlacedSound> = {}): PlacedSound => ({ id, path: `${id}.wav`, label: id, track: -1, trimIn: 0, length: 5, duration: 9, volume: 1, globalStart, ...over });

function make() {
  const made: any[] = [];
  const sounds = soundPlayer(() => {
    const el: any = { dataset: {}, src: "", currentTime: 0, playbackRate: 1, volume: 1, paused: true, removeAttribute: () => (el.src = "") };
    el.play = vi.fn(async () => void (el.paused = false));
    el.pause = vi.fn(() => (el.paused = true));
    made.push(el);
    return el;
  });
  const of = (id: string) => made.filter((el) => el.src === `/${id}.wav`);
  return { sounds, of, sync: (list: PlacedSound[], time: number, playing = true) => sounds.sync(list, time, playing, (p) => `/${p}`) };
}

it("plays each at its own place in its file, two at once", () => {
  const { of, sync } = make();
  sync([sound("a", 2, { trimIn: 1 }), sound("b", 4, { speed: 2, volume: 1.4 })], 5);
  expect(of("a")[0]).toMatchObject({ currentTime: 4, paused: false, volume: 1 });
  expect(of("b")[0]).toMatchObject({ currentTime: 2, playbackRate: 2, paused: false, volume: 1 });
});

it("plays a fade as it goes, also of a sound louder than 100%", () => {
  const { of, sync } = make();
  const list = [{ ...sound("a", 2, { volume: 0.5 }), fades: { in: [2, 2], out: [6, 1] } }, { ...sound("b", 2, { volume: 1.5 }), fades: { in: [2, 2] } }] as HeardSound[];
  sync(list, 3);
  expect([of("a")[0].volume, of("b")[0].volume]).toEqual([0.25, 0.75]);
  sync(list, 6.5);
  expect([of("a")[0].volume, of("b")[0].volume]).toEqual([0.25, 1]);
});

it("does not play outside its time, but is loaded shortly before, at its first second", () => {
  const { of, sync } = make();
  const list = [sound("a", 10, { trimIn: 2 })];
  sync(list, 5);
  expect(of("a")).toEqual([]);
  sync(list, 8);
  expect(of("a")[0]).toMatchObject({ currentTime: 2, paused: true });
  sync(list, 10.1);
  expect(of("a")).toHaveLength(1);
  expect(of("a")[0].paused).toBe(false);
  const el = of("a")[0];
  sync(list, 15);
  expect(el).toMatchObject({ paused: true, src: "" });
});

it("goes on by itself while it is in time, and jumps when it is not", () => {
  const { of, sync } = make();
  const list = [sound("a", 0)];
  sync(list, 1);
  of("a")[0].currentTime = 1.2;
  sync(list, 1.1);
  expect(of("a")[0].currentTime).toBe(1.2);
  sync(list, 3);
  expect(of("a")[0].currentTime).toBe(3);
});

it("rests while the video is paused, and lets go of one that is gone", () => {
  const { of, sync, sounds } = make();
  sync([sound("a", 0), sound("b", 0)], 1, false);
  expect(of("a")[0]).toMatchObject({ currentTime: 1, paused: true });
  const b = of("b")[0];
  sync([sound("a", 0)], 1);
  expect(b).toMatchObject({ paused: true, src: "" });
  const a = of("a")[0];
  sounds.pause();
  expect(a.paused).toBe(true);
  sounds.clear();
  expect(a.src).toBe("");
});

it("repeats a song from its start, and does not jump when it has just gone round", () => {
  const { of, sync } = make();
  const list = [sound("a", 0, { role: "music", trimIn: 1, length: 30, duration: 9 })];
  sync(list, 10);
  expect(of("a")[0]).toMatchObject({ loop: true, currentTime: 2 });
  of("a")[0].currentTime = 0.1;
  sync(list, 16.95);
  expect(of("a")[0].currentTime).toBe(0.1);
});

it("asks the file how long a song is when the project does not know", () => {
  const { of, sync } = make();
  const list = [sound("a", 0, { role: "music", length: 30, duration: 0 })];
  sync(list, 1);
  of("a")[0].duration = 4;
  sync(list, 10);
  expect(of("a")[0].currentTime).toBe(2);
});
