// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from "vitest";

let read = vi.fn(async (_p: string) => "");
vi.mock("@tauri-apps/api/core", () => ({ convertFileSrc: (p: string) => p, invoke: vi.fn() }));
vi.mock("@tauri-apps/api/path", () => ({ join: async (...p: string[]) => p.join("/") }));
vi.mock("@tauri-apps/plugin-fs", () => ({ exists: async () => true, readTextFile: (p: string) => read(p) }));
vi.mock("../../../src/services/projectfs/paths", () => ({
  toAbsoluteProjectPath: async (p: string) => p.replace("C:/old", "C:/new"),
  toRelativeProjectPath: (p: string) => p,
  writeFileSafely: vi.fn(),
}));

import { cardStateAt, cardTrace, clearCardTraces, type Trace } from "../../../src/features/editor/cards";
import { afterRender, layout, mergeRender, placedOverlays, splitAt, timelineFromEditorState, timelineFromPipeline, toManifest } from "../../../src/features/editor/model";
import { loadTimelineData } from "../../../src/services/projectfs/timeline";

Object.defineProperty(HTMLMediaElement.prototype, "load", { value() {} });
Object.defineProperty(HTMLMediaElement.prototype, "src", { set() { setTimeout(() => this.onerror?.()); } });

const TRACE = "C:/old/p/assets/video/route/02_waypoint_01_a.cards.json";
const png = (n: string) => `C:/old/p/assets/video/route/${n}.png`;
const cards = [
  { name: "next", by: "window", x: 10, y: 20, width: 300, height: 100, anim: "none", states: { "0-1": png("n01"), "1-2": png("n12") }, trace: TRACE },
  { name: "leg_rail", by: "share", x: 30, y: 900, width: 700, height: 70, anim: "none", states: { "0": png("r0"), "50": png("r50"), "100": png("r100") }, trace: TRACE },
  { name: "compass", by: "heading", x: 1800, y: 20, width: 90, height: 120, anim: "none", states: { "0": png("c0"), "90": png("c90") }, trace: TRACE },
  { name: "custom1", by: "none", x: 5, y: 5, width: 50, height: 50, anim: "fade", states: { "0": png("b") }, trace: TRACE },
];
const raw = () => ({
  video_tracks: [
    { file_path: "a_1.mp4", clip_start: 0, cards },
    { file_path: "a_2.mp4", clip_start: 6.5, cards },
    { file_path: "intro.mp4" },
  ],
});
const probe = async () => 10;
const trace: Trace = {
  seconds: [0, 1, 2, 3],
  share: [0, 0.5, 0.5, 1],
  heading: [0, 0, 90, 90],
  window: [[0, 1], [0, 1], [1, 2], [1, 2]],
  clip_starts: [0, 6.5],
};

beforeEach(() => clearCardTraces());

describe("cardStateAt", () => {
  const by = (name: string) => timelineFromPipeline(raw(), probe).then((t) => t.overlays!.find((o) => o.card!.name === name)!.card!);
  it("picks the next card by window, at start, middle and end", async () => {
    const c = await by("next");
    expect([0, 1.5, 3, 99].map((s) => cardStateAt(c, trace, s))).toEqual([png("n01"), png("n01"), png("n12"), png("n12")]);
  });
  it("picks the rail by share (nearest earlier sample)", async () => {
    const c = await by("leg_rail");
    expect([0, 1.9, 3].map((s) => cardStateAt(c, trace, s))).toEqual([png("r0"), png("r50"), png("r100")]);
  });
  it("picks the compass by heading and a plain card always", async () => {
    const c = await by("compass");
    expect([0, 2].map((s) => cardStateAt(c, trace, s))).toEqual([png("c0"), png("c90")]);
    expect(cardStateAt(await by("custom1"), trace, 2)).toBe(png("b"));
  });
  it("reads a trace once", async () => {
    read = vi.fn(async () => JSON.stringify({ trace }));
    await cardTrace(TRACE);
    expect((await cardTrace(TRACE)).seconds).toEqual(trace.seconds);
    expect(read).toHaveBeenCalledTimes(1);
  });
});

describe("loading", () => {
  it("makes one card overlay per card per entry of a leg, on one layer above V2", async () => {
    const t = await timelineFromPipeline(raw(), probe);
    const o = t.overlays!;
    expect(o).toHaveLength(8);
    expect(new Set(o.map((x) => x.track))).toEqual(new Set([1]));
    expect(o.every((x) => x.kind === "card" && x.start === 0 && x.end === 10)).toBe(true);
    expect(o.map((x) => x.card!.clipStart)).toEqual([0, 0, 0, 0, 6.5, 6.5, 6.5, 6.5]);
    expect(o.filter((x) => x.segmentId === t.segments[0].id)).toHaveLength(4);
    expect(o[3]).toMatchObject({ animIn: "fade", x: 5, width: 50, card: { name: "custom1", by: "none", trace: TRACE } });
  });

  it("keeps a moved card across a reload, for every entry of the leg", async () => {
    const prev = await timelineFromPipeline(raw(), probe);
    prev.overlays = prev.overlays!.map((o) => (o.card!.name === "next" ? { ...o, x: 700, y: 40, width: 400, hidden: true } : o));
    const next = await timelineFromPipeline(raw(), probe);
    for (const after of [afterRender(prev, next), afterRender({ ...prev, customized: true }, next)]) {
      const moved = after.overlays!.filter((o) => o.card!.name === "next");
      expect(moved).toHaveLength(2);
      expect(moved.every((o) => o.x === 700 && o.y === 40 && o.width === 400 && o.hidden)).toBe(true);
      expect(after.overlays!.find((o) => o.card!.name === "compass")!.x).toBe(1800);
      expect(after.overlays!.every((o) => after.segments.some((s) => s.id === o.segmentId))).toBe(true);
    }
  });

  it("a re-render at a bigger size takes the new size, keeps a moved card's place and a resized card's size", async () => {
    const prev = await timelineFromPipeline(raw(), probe);
    prev.overlays = prev.overlays!.map((o) =>
      o.card!.name === "next" ? { ...o, x: 700 } : o.card!.name === "leg_rail" ? { ...o, width: 900, height: 90 } : o,
    );
    const bigger = raw();
    bigger.video_tracks[0].cards = cards.map((c) => ({ ...c, width: c.width * 2, height: c.height * 2 }));
    const after = afterRender(prev, await timelineFromPipeline(bigger, probe));
    const first = (n: string) => after.overlays!.find((o) => o.card!.name === n && o.segmentId === after.segments[0].id)!;
    expect(first("next")).toMatchObject({ x: 700, width: 600, height: 200 });
    expect(first("leg_rail")).toMatchObject({ width: 900, height: 90 });
  });

  it("a card nobody moved goes where the new layout puts it, a moved one stays", async () => {
    const prev = await timelineFromPipeline(raw(), probe);
    prev.overlays = prev.overlays!.map((o) => (o.card!.name === "next" ? { ...o, x: 700 } : o));
    const relaid = raw();
    for (const track of relaid.video_tracks) if (track.cards) track.cards = cards.map((c) => ({ ...c, x: 1, y: 2 }));
    const next = await timelineFromPipeline(relaid, probe);
    for (const after of [afterRender(prev, next), afterRender({ ...prev, customized: true }, next)]) {
      const spot = (n: string) => after.overlays!.filter((o) => o.card!.name === n).map((o) => [o.x, o.y]);
      expect(spot("compass")).toEqual([[1, 2], [1, 2]]);
      expect(spot("next")).toEqual([[700, 20], [700, 20]]);
    }
  });

  it("merge puts the cards on the user's own clip ids", async () => {
    const prev = { ...(await timelineFromPipeline(raw(), probe)), customized: true };
    const next = await timelineFromPipeline(raw(), probe);
    const merged = mergeRender(prev, next);
    expect(merged.overlays!.map((o) => o.segmentId).every((id) => prev.segments.some((s) => s.id === id))).toBe(true);
  });

  it("resolves card paths through toAbsoluteProjectPath", async () => {
    read = vi.fn(async () => JSON.stringify({ ...raw(), editor_stale: false }));
    const t = (await loadTimelineData("C:/new/p")).timeline;
    const c = t.overlays![0].card!;
    expect(c.trace).toBe("C:/new/p/assets/video/route/02_waypoint_01_a.cards.json");
    expect(Object.values(c.states).every((p) => p.startsWith("C:/new/"))).toBe(true);
  });
});

describe("trims and splits", () => {
  it("a left trim moves the trace time of the card", async () => {
    const t = await timelineFromPipeline(raw(), probe);
    t.segments[0] = { ...t.segments[0], trimIn: 2 };
    const { placed } = layout(t);
    const o = placedOverlays(t, placed).find((x) => x.card?.name === "next" && x.segmentId === t.segments[0].id)!;
    expect(o.card!.clipStart).toBe(2);
    expect(toManifest("p", t).overlays![0].card!.clipStart).toBe(2);
  });
  it("a split keeps the second piece in step with its video", async () => {
    const t = await timelineFromPipeline(raw(), probe);
    const cut = splitAt(t, 4)!;
    const { placed } = layout(cut);
    const pieces = placedOverlays(cut, placed).filter((x) => x.card?.name === "next").map((x) => [x.globalStart, x.card!.clipStart]);
    // piece 1 at 0 from trace 0; piece 2 at 4 from trace 4; the second entry (clip_start 6.5) is unchanged
    expect(pieces).toEqual([[0, 0], [4, 4], [10, 6.5]]);
  });
});

describe("toManifest", () => {
  it("exports each card with its data and the frame, and the editor state reads back", async () => {
    const t = await timelineFromPipeline(raw(), probe);
    const m = toManifest("p", t);
    const o = m.overlays!;
    expect(o).toHaveLength(8);
    expect(o[0]).toMatchObject({ kind: "card", x: 10, y: 20, width: 300, height: 100, start: 0, end: 10, frame: [1920, 1080], card: { name: "next", by: "window", trace: TRACE, clipStart: 0 } });
    expect(o[4]).toMatchObject({ start: 10, end: 20, card: { clipStart: 6.5 } });
    expect(timelineFromEditorState(JSON.parse(JSON.stringify(m)))!.overlays).toEqual(t.overlays);
  });
  it("leaves out a hidden card", async () => {
    const t = await timelineFromPipeline(raw(), probe);
    t.overlays![0] = { ...t.overlays![0], hidden: true };
    expect(toManifest("p", t).overlays).toHaveLength(7);
  });
});
