// @vitest-environment jsdom
import { readdirSync, readFileSync } from "node:fs";
import { gsap } from "gsap";
import { describe, expect, it } from "vitest";
import { LEGACY_BOARD, type Board } from "../../../src/features/editor/photoBoard";

const dir = "src-tauri/src-python/assets/photoboard";
const run = new Function(readFileSync(`${dir}/board.js`, "utf8"));
run();
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const NaviviBoard = (globalThis as any).NaviviBoard;

const sp = (n: string, x = 100) => ({ src: n, x, y: 100, w: 50, h: 50, angle: 3 });
const spec = (layers: Board) => ({
  size: [1280, 720],
  background: "data:image/png;base64,AA==",
  pieces: {
    photos: [sp("p0"), sp("p1"), sp("p2")],
    trails: [[sp("t0a"), sp("t0b")], [sp("t1a"), sp("t1b")], [sp("t2a"), sp("t2b")]],
    stamp: [sp("s")],
    powered_by: { footer: [sp("f")], center: [sp("c")] },
  },
  layers,
});
const build = (layers: Board = LEGACY_BOARD) => {
  const root = document.createElement("div");
  document.body.append(root);
  return { root, b: NaviviBoard.build(root, spec(layers), gsap) };
};
const img = (root: HTMLElement, name: string) => [...root.querySelectorAll("img")].find((i) => i.getAttribute("src") === name)!;
const shown = (el: Element) => Number(gsap.getProperty(el, "opacity")) > 0 && Number(gsap.getProperty(el, "scale")) > 0;

describe("board.js", () => {
  it("lasts today's formula and does not autoplay", () => {
    const { b } = build();
    expect(b.duration).toBeCloseTo(4.725, 6);
    expect(b.timeline.paused()).toBe(true);
  });

  it("pops photo 0 at 0.3 over 0.35", () => {
    const { root, b } = build();
    b.timeline.seek(0.29, false);
    expect(shown(img(root, "p0"))).toBe(false);
    b.timeline.seek(0.66, false);
    expect(shown(img(root, "p0"))).toBe(true);
  });

  it("is busy only while a tween runs", () => {
    const { b } = build();
    expect(b.busy(0.5)).toBe(true);
    expect(b.busy(b.duration - 1.0)).toBe(false);
    expect(b.busy(b.duration - 0.2)).toBe(false); // out "none": the pieces stay to the end
  });

  it("out none keeps the pieces to the last moment; an out preset fades them over the last 0.4 s", () => {
    const none = build();
    none.b.timeline.seek(none.b.duration - 0.01, false);
    expect(shown(img(none.root, "p0"))).toBe(true);
    const fade = build({ ...LEGACY_BOARD, photos: { ...LEGACY_BOARD.photos, out: "fade" } });
    expect(fade.b.busy(fade.b.duration - 0.2)).toBe(true);
    fade.b.timeline.seek(fade.b.duration, false);
    expect(shown(img(fade.root, "p0"))).toBe(false);
  });

  it("hidden layer adds no elements and keeps the others' timing", () => {
    const { root, b } = build({ ...LEGACY_BOARD, photos: { ...LEGACY_BOARD.photos, hidden: true } });
    expect(img(root, "p0")).toBeUndefined();
    expect(b.duration).toBeCloseTo(4.725, 6);
  });

  it("place decides which Powered by sprites exist", () => {
    const f = build({ ...LEGACY_BOARD, powered_by: { ...LEGACY_BOARD.powered_by, place: "footer" } });
    expect(img(f.root, "f")).toBeDefined();
    expect(img(f.root, "c")).toBeUndefined();
    const c = build();
    expect(img(c.root, "c")).toBeDefined();
    expect(img(c.root, "f")).toBeUndefined();
  });

  it("vendored gsap file version equals package.json", () => {
    const want = JSON.parse(readFileSync("package.json", "utf8")).dependencies.gsap;
    expect(readdirSync(dir)).toContain(`gsap-${want}.min.js`);
  });
});
