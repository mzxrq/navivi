// @vitest-environment jsdom
import { act, cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "@lingui/react";
import { i18n } from "@lingui/core";

vi.mock("@tauri-apps/api/core", () => ({ convertFileSrc: (p: string) => `http://asset.localhost/${encodeURIComponent(p)}` }));

import { LiveWalks } from "../../../../src/features/editor/live/LiveWalks";
import { liveFrame, livePageUrl, pieceOf, type LiveWalk } from "../../../../src/features/editor/live/livePage";
import { fadeIns, layout, type Segment } from "../../../../src/features/editor/model";
import { player } from "../../../../src/features/editor/player";

const KEY = "pk.test-key";
const plan = (leg: number, clips = [{ file: `02_waypoint_0${leg}_X.mp4`, start: 0 }], frames = 240) => ({ path: `C:\\cache\\live\\p\\0${leg}\\plan.json`, made: 7, fps: 24, size: [1920, 1080] as [number, number], frames, clips });
const walk = (leg: number, over: Partial<LiveWalk> = {}): LiveWalk => ({ leg, color: [1, 2, 3], recorded: true, plan: plan(leg), ...over });
const clip = (file: string, over: Partial<Segment> = {}): Segment =>
  ({ id: file, label: file, kind: "waypoint", video: `assets/video/route/${file}`, videoDuration: 10, trimIn: 0, trimOut: 10, audioOffset: 0, volume: 1, muted: false, fadeIntoNext: 0, ...over }) as Segment;

describe("liveFrame", () => {
  const cut = plan(9, [{ file: "02_waypoint_09_X.mp4", start: 0 }, { file: "02_waypoint_09_X_cont2.mp4", start: 100 }], 240);
  const at = (seg: Segment, local: number) => liveFrame(pieceOf([walk(9, { plan: cut })], seg)!, seg, local);

  it("follows trims, splits and held last frames", () => {
    expect(at(clip("02_waypoint_09_X.mp4", { trimIn: 1, trimOut: 3 }), 0.5)).toBe(36);
    expect(at(clip("02_waypoint_09_X.mp4", { trimIn: 2, trimOut: 4, cont: true }), 0)).toBe(48);
    expect(at(clip("02_waypoint_09_X.mp4", { trimIn: 0, trimOut: 2 }), 9)).toBe(48); // the voice runs on over the last picture
    expect(at(clip("02_waypoint_09_X.mp4", { trimIn: 1, trimOut: 4, speed: 2 }), 0.5)).toBe(48); // the clip's speed
    expect(at(clip("02_waypoint_09_X.mp4"), 13 / 24)).toBe(13); // no rounding down of 12.999…
  });
  it("starts the second piece where the first ends, and never leaves a piece", () => {
    expect(at(clip("02_waypoint_09_X_cont2.mp4"), 1)).toBe(124);
    expect(at(clip("02_waypoint_09_X_cont2_padded.mp4", { videoDuration: 20, trimOut: 20 }), 19)).toBe(239);
    expect(at(clip("02_waypoint_09_X.mp4"), 9.9)).toBe(99);
  });
  it("leaves the user's own footage and burned-in subtitles to their video", () => {
    const walks = [walk(9, { plan: cut })];
    expect(pieceOf(walks, clip("mine.mp4", { replacedFrom: "assets/video/route/02_waypoint_09_X.mp4" }))).toBeNull();
    expect(pieceOf(walks, clip("02_waypoint_09_X.mp4", { own: true }))).toBeNull();
    expect(pieceOf(walks, clip("02_waypoint_09_X_subtitled.mp4"))).toBeNull();
    expect(pieceOf([walk(9, { plan: null })], clip("02_waypoint_09_X.mp4"))).toBeNull();
  });
});

it("puts the map key in the page's address only", () => {
  expect(livePageUrl(plan(1), "a b")).toBe(`http://asset.localhost/${encodeURIComponent("C:/cache/live/p/01/leg.html")}?v=7#a%20b`);
});

describe("LiveWalks", () => {
  const posts: { leg: string; message: any }[] = [];
  const onChange = vi.fn();
  const live = { current: new Set<number>() };
  const onNeed = vi.fn();
  const show = (segments: Segment[], walks: LiveWalk[], colorOf = (_leg: number) => [1, 2, 3] as [number, number, number], making: number[] = []) => {
    const { placed } = layout({ segments } as never);
    return (
      <I18nProvider i18n={i18n}>
        <LiveWalks placed={placed} fades={fadeIns(placed)} walks={walks} mapKey={KEY} colorOf={colorOf} live={live} onChange={onChange} making={making} onNeed={onNeed} />
      </I18nProvider>
    );
  };
  const frames = (c: HTMLElement) => [...c.querySelectorAll("iframe")];
  const flush = async (ms = 300) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)));
  const say = (frame: HTMLIFrameElement, data: object) => act(() => void window.dispatchEvent(new MessageEvent("message", { data, source: frame.contentWindow })));
  const load = async (frame: HTMLIFrameElement) => {
    vi.spyOn(frame.contentWindow!, "postMessage").mockImplementation(((message: any) => posts.push({ leg: frame.dataset.leg!, message })) as never);
    act(() => void frame.dispatchEvent(new Event("load")));
    await flush(0);
  };
  const go = (time: number) => act(() => player.set({ time, playing: false }));

  beforeEach(() => {
    i18n.loadAndActivate({ locale: "en", messages: {} });
    vi.useFakeTimers();
    posts.length = 0;
    live.current = new Set();
    vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, text: async () => `{"plan":1}` })));
    player.set({ time: 0, playing: false });
  });
  afterEach(() => {
    cleanup();
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  const three = [clip("02_waypoint_01_X.mp4"), clip("02_waypoint_02_X.mp4"), clip("02_waypoint_03_X.mp4")];
  const all = [walk(1), walk(2), walk(3)];

  it("keeps this walk and the next one, never more than two", async () => {
    const { container } = render(show(three, all));
    await flush();
    expect(frames(container).map((f) => f.dataset.leg)).toEqual(["1", "2"]);
    const second = frames(container)[1];
    go(12);
    await flush();
    expect(frames(container).map((f) => f.dataset.leg)).toEqual(["2", "3"]);
    expect(frames(container)[0]).toBe(second); // not loaded again
  });

  it("keeps the walk before while it dissolves", async () => {
    const { container } = render(show([clip("02_waypoint_01_X.mp4", { fadeIntoNext: 1 }), three[1], three[2]], all));
    go(9.99);
    await flush();
    go(10.2);
    await flush();
    expect(frames(container).map((f) => f.dataset.leg)).toEqual(["1", "2"]);
    for (const f of frames(container)) {
      await load(f);
      say(f, { ready: true });
    }
    go(10.5);
    const [before, now] = frames(container).map((f) => f.parentElement!.style);
    expect([now.opacity, before.opacity]).toEqual(["1", "0.5"]);
    expect(Number(before.zIndex)).toBeGreaterThan(Number(now.zIndex));
    expect(posts.filter((p) => p.leg === "1").map((p) => p.message)).toContainEqual({ show: 239 });
  });

  it("moves the walk before away, on its own element", async () => {
    const { container } = render(show([clip("02_waypoint_01_X.mp4", { fadeIntoNext: 1, transition: "slide" }), three[1], three[2]], all));
    go(10.2);
    await flush();
    for (const f of frames(container)) {
      await load(f);
      say(f, { ready: true });
    }
    go(10.5);
    const [before, now] = frames(container).map((f) => f.parentElement!.style);
    expect([before.transform, before.opacity, now.transform]).toEqual(["translateX(-50%)", "1", ""]);
  });

  it("sends the player, the plan and then each new frame once", async () => {
    const { container } = render(show(three, all));
    await flush();
    const [first] = frames(container);
    expect(first.getAttribute("sandbox")).toBe("allow-scripts");
    expect(first.src.endsWith(`#${KEY}`)).toBe(true);
    await load(first);
    expect(posts[0].message.script).toContain("livePlayer");
    expect(posts[1].message).toEqual({ plan: `{"plan":1}`, base: `http://asset.localhost/${encodeURIComponent("C:/cache/live/p/01/")}`, frame: 0, color: [1, 2, 3] });
    expect(JSON.stringify(posts)).not.toContain(KEY);
    say(first, { ready: true });
    posts.length = 0;
    go(1);
    go(1.001);
    expect(posts.map((p) => p.message)).toEqual([{ show: 24 }]);
  });

  it("starts again with a walk it had let go, or that was made again", async () => {
    const { container, rerender } = render(show(three, all));
    await flush();
    await load(frames(container)[0]);
    say(frames(container)[0], { ready: true });
    go(25);
    await flush();
    go(1);
    await flush();
    expect(frames(container)[0].dataset.leg).toBe("1");
    expect([...live.current]).toEqual([]);
    const old = frames(container)[0];
    rerender(show(three, [walk(1, { plan: { ...plan(1), made: 8 } }), walk(2), walk(3)]));
    expect(frames(container)[0]).not.toBe(old);
  });

  it("shows the video until the page is ready, and again when it fails", async () => {
    const { container } = render(show(three, all));
    await flush();
    const [first] = frames(container);
    await load(first);
    expect(first.parentElement!.style.opacity).toBe("0");
    expect([...live.current]).toEqual([]);
    say(first, { ready: true });
    expect(first.parentElement!.style.opacity).toBe("1");
    expect([...live.current]).toEqual([1]);
    say(first, { failed: "no map" });
    expect([...live.current]).toEqual([]);
    expect(frames(container).map((f) => f.dataset.leg)).not.toContain("1"); // its map is let go
    expect(onChange).toHaveBeenCalledTimes(2);
  });

  it("gives up after 15 s, and says so only when the video has another color", async () => {
    const { container, rerender } = render(show(three, all));
    await flush();
    await flush(15000);
    expect(container.textContent).toBe("");
    rerender(show(three, all, () => [9, 9, 9]));
    expect(container.textContent).toContain("The live map could not be shown");
  });

  it("says Generating only while a walk with a new color is not ready", async () => {
    const { container } = render(show(three, [walk(1, { recorded: false }), walk(2)]));
    await flush();
    expect(container.textContent).toBe("Generating");
    const [first] = frames(container);
    await load(first);
    say(first, { ready: true });
    expect(container.textContent).toBe("");
    go(12);
    expect(container.textContent).toBe("");
  });

  it("asks for a missing plan of the walk on screen only, and says Generating while it is made", async () => {
    const files = [clip("02_waypoint_01_B.mp4"), clip("02_waypoint_02_C.mp4")];
    const without = [walk(1, { plan: null }), walk(2, { plan: null })];
    const { container, rerender } = render(show(files, without));
    await flush(2000);
    expect(onNeed).not.toHaveBeenCalled(); // the video has the color
    rerender(show(files, without, () => [9, 9, 9]));
    await flush(500);
    rerender(show(files, without, () => [8, 8, 8]));
    await flush(2000);
    expect(onNeed.mock.calls).toEqual([[1]]);
    expect(container.textContent).toBe(""); // a walk that cannot have one plays its video
    rerender(show(files, without, () => [8, 8, 8], [1]));
    expect(container.textContent).toBe("Generating");
  });

  it("sends a new color to the page", async () => {
    const { container, rerender } = render(show(three, all));
    await flush();
    await load(frames(container)[0]);
    say(frames(container)[0], { ready: true });
    rerender(show(three, all, () => [9, 9, 9]));
    expect(posts.pop()!.message).toEqual({ color: [9, 9, 9] });
  });

  it("does not try a failed page again on every edit of the timeline", async () => {
    const { container, rerender } = render(show(three, all));
    await flush();
    await load(frames(container)[0]);
    say(frames(container)[0], { failed: "no map" });
    rerender(show(three, [...all]));
    await flush();
    expect(frames(container).map((f) => f.dataset.leg)).not.toContain("1");
  });

  it("removes everything with the editor and ignores late answers", async () => {
    const { container, unmount } = render(show(three, all));
    await flush();
    const [first] = frames(container);
    const from = first.contentWindow;
    unmount();
    onChange.mockClear();
    window.dispatchEvent(new MessageEvent("message", { data: { ready: true }, source: from }));
    await flush(20000);
    expect(onChange).not.toHaveBeenCalled();
    expect(live.current.size).toBe(0);
    expect(document.querySelectorAll("iframe")).toHaveLength(0);
  });
});
