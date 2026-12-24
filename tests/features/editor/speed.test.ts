import { describe, expect, it } from "vitest";
import { clampSpeed, splitAt, trimmedLength, type Segment } from "../../../src/features/editor/model";

const seg = (p: Partial<Segment> = {}) => ({ id: "a", kind: "route", label: "a", video: "a.mp4", videoDuration: 10, trimIn: 0, trimOut: 10, fadeIntoNext: 0, ...p }) as Segment;

describe("clip speed", () => {
  it("scales the length", () => {
    expect(trimmedLength(seg({ speed: 2 }))).toBe(5);
    expect(trimmedLength(seg({ speed: 0.5 }))).toBe(20);
    expect(trimmedLength(seg())).toBe(10);
  });
  it("clamps to 0.25-4", () => {
    expect(clampSpeed(9)).toBe(4);
    expect(clampSpeed(0.01)).toBe(0.25);
  });
  it("splits at the source time the playhead shows", () => {
    const tl: any = { segments: [seg({ speed: 2 })], subtitles: [], texts: [], overlays: [], sounds: [] };
    const out: any = splitAt(tl, 2);
    expect(out).not.toBeNull();
    const [a, b] = out.segments;
    expect(a.trimOut).toBe(4);
    expect(b.trimIn).toBe(4);
  });
});
