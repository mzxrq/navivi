// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";

vi.mock("@tauri-apps/api/core", () => ({ convertFileSrc: (p: string) => p, invoke: async () => "" }));
vi.mock("../../../src/hooks/useBackgroundWork", () => ({ useBackground: () => ({ jobs: [], parts: [], left: [], failed: {}, errors: {} }), useWorkProgress: () => null }));
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ({ waypoints: [{ id: "s", name: "Start" }, { id: "f", name: "Falls" }], settings: {}, metadata: {}, updateSettings: vi.fn(), setIsDirty: vi.fn() }) }));
vi.mock("../../../src/hooks/useUI", () => ({ useUI: () => ({ isRendering: false, showToast: vi.fn() }) }));

import { showGroup } from "../../../src/features/editor/Groups";
import { Inspector } from "../../../src/features/editor/Inspector";
import { TimelinePane } from "../../../src/features/editor/TimelinePane";
import { clipLength, emptyTimeline, layout, placedSounds, type Segment, type Sound, type TimelineData } from "../../../src/features/editor/model";

const clip = (id: string, over: Partial<Segment> = {}): Segment => ({ id, label: "02_waypoint_01_Falls", kind: "route", video: `02_waypoint_01_Falls.mp4`, videoDuration: 10, trimIn: 0, trimOut: 10, fadeIntoNext: 0, ...over });
const voice = (id: string, over: Partial<Sound> = {}): Sound => ({ id, path: `${id}.wav`, label: id, track: -1, role: "voice", link: { clip: "a", at: 1 }, trimIn: 0, length: 6, duration: 6, volume: 1, ...over });
const own = (id: string, over: Partial<Sound> = {}): Sound => ({ ...voice(id), track: 0, role: "clip", follows: true, link: { clip: "b", at: 0 }, length: 10, duration: 10, volume: 0.5, ...over });
const made = (sounds: Sound[] = [voice("v"), voice("w", { link: { clip: "b", at: 0 } }), own("o")]): TimelineData => ({ ...emptyTimeline(), segments: [clip("a"), clip("b")], sounds });

const commit = vi.fn();
const onSelect = vi.fn();
const last = (): TimelineData => commit.mock.calls[commit.mock.calls.length - 1][0];
const nothing = vi.fn();
const show = (ui: React.ReactElement) => render(<I18nProvider i18n={i18n}>{ui}</I18nProvider>);
const panel = (selection: any, timeline = made()) =>
  show(<Inspector timeline={timeline} selection={selection} total={layout(timeline).total} commit={commit} onSelect={onSelect} onDuplicate={nothing} onRemoveSegment={nothing} onRemoveCues={nothing} onSaveSrt={nothing} onRedrawOverlay={nothing} onCardEdit={nothing} />);
const row = (label: string) => [...document.querySelectorAll("span")].find((s) => s.textContent === label)?.parentElement?.querySelector("input") as HTMLInputElement;
const type = (label: string, value: string) => {
  fireEvent.change(row(label), { target: { value } });
  fireEvent.blur(row(label));
};
const at = (t: TimelineData, id: string) => placedSounds(t, layout(t).placed).find((s) => s.id === id)!;

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
  commit.mockClear();
  onSelect.mockClear();
});
afterEach(() => (cleanup(), vi.unstubAllGlobals()));

describe("the panel of a voice", () => {
  it("has its own settings", () => {
    panel({ type: "sound", id: "v" });
    for (const text of ["Narration", "Linked to clip", "Starts after", "Volume", "Apply this volume to all clips", "Mute", "Duplicate", "Remove"]) expect(screen.getAllByText(text).length, text).toBeGreaterThan(0);
    expect(row("Starts after").value).toBe("1.00");
  });

  it("fades in and out, up to five seconds", () => {
    panel({ type: "sound", id: "v" });
    const set = (name: string, value: string) => {
      const slider = screen.getByRole("slider", { name });
      expect(slider).toMatchObject({ min: "0", max: "5", step: "0.1" });
      fireEvent.change(slider, { target: { value } });
      fireEvent.keyUp(slider);
    };
    set("Fade in", "1.5");
    expect(last().sounds![0].fadeIn).toBe(1.5);
    set("Fade out", "2");
    expect(last().sounds![0].fadeOut).toBe(2);
    cleanup();
    panel({ type: "sound", id: "v" }, made([voice("v", { fadeIn: 1.5 })]));
    expect(screen.getByText("1.5 s")).toBeTruthy();
    set("Fade in", "0");
    expect(last().sounds![0]).not.toHaveProperty("fadeIn", 0);
  });

  it("starts at a typed time, linked or not", () => {
    panel({ type: "sound", id: "v" });
    type("Starts after", "2.5");
    expect(last().sounds![0].link).toEqual({ clip: "a", at: 2.5 });
    fireEvent.click(screen.getByRole("switch", { name: "Linked to clip" }));
    expect(last().sounds![0]).toMatchObject({ start: 1 });
    expect(last().sounds![0].link).toBeUndefined();
    cleanup();
    panel({ type: "sound", id: "v" }, last());
    type("Starts at", "4");
    expect(at(last(), "v").globalStart).toBe(4);
  });

  it("its volume can be used for every narration, not for other audio", () => {
    panel({ type: "sound", id: "v" }, made([voice("v", { volume: 0.4 }), voice("w"), own("o")]));
    fireEvent.click(screen.getByText("Apply this volume to all clips"));
    expect(last().sounds!.map((s) => s.volume)).toEqual([0.4, 0.4, 0.5]);
  });

  it("plays from a later second without moving", () => {
    panel({ type: "sound", id: "v" });
    type("Play from", "2");
    expect(at(last(), "v")).toMatchObject({ globalStart: 1, trimIn: 2, length: 4 });
  });

  it("mute and remove change only it", () => {
    panel({ type: "sound", id: "v" });
    fireEvent.click(screen.getByRole("switch", { name: "Mute narration" }));
    expect(last().sounds!.map((s) => !!s.muted)).toEqual([true, false, false]);
    fireEvent.click(screen.getByText("Remove"));
    expect(last().sounds!.map((s) => s.id)).toEqual(["w", "o"]);
    expect(layout(last()).total).toBe(20);
  });
});

it("the panel of a clip's own sound says so", () => {
  panel({ type: "sound", id: "o" });
  expect(screen.getByText("Original sound")).toBeTruthy();
  expect(screen.getByText("Apply this volume to all videos")).toBeTruthy();
  expect(screen.queryByText("Apply this volume to all clips")).toBeNull();
});

describe("the panel of a clip", () => {
  it("has no narration in it", () => {
    panel({ type: "segment", id: "a" });
    for (const text of ["Narration", "Linked to clip", "Remove narration", "Original sound"]) expect(screen.queryByText(text), text).toBeNull();
  });

  it("another speed makes it as long as its picture; Fit to narration as long as its voice", () => {
    showGroup("clip", "speed");
    const t = made([voice("v", { length: 14, duration: 14 })]);
    panel({ type: "segment", id: "a" }, t);
    expect(clipLength(t, t.segments[0])).toBe(15.5);
    fireEvent.click(screen.getByText("2×"));
    expect(clipLength(last(), last().segments[0])).toBe(5);
    fireEvent.click(screen.getByText("Fit to narration"));
    expect(clipLength(last(), last().segments[0])).toBeCloseTo(15.5, 0);
  });
});

const song = (id: string, start: number, length: number, over: Partial<Sound> = {}): Sound => ({ id, path: `${id}.mp3`, label: id, track: -2, role: "music", start, trimIn: 0, length, duration: 6, volume: 0.25, duck: true, ...over });

describe("songs in the panel", () => {
  const two = made([song("Morning", 0, 8), song("Sea", 10, 10, { toEnd: true })]);

  it("one has its own settings, and can be longer than its file", () => {
    panel({ type: "sound", id: "Morning" }, two);
    for (const text of ["Starts at", "Length", "Play from", "Volume", "Lower under voice", "Mute", "Duplicate", "Remove"]) expect(screen.getAllByText(text).length, text).toBeGreaterThan(0);
    for (const text of ["Linked to clip", "Whole video", "Apply this volume to all clips"]) expect(screen.queryByText(text), text).toBeNull();
    type("Length", "9");
    expect(last().sounds![0].length).toBe(9);
    fireEvent.click(screen.getByRole("switch", { name: "Lower under voice" }));
    expect(last().sounds![0].duck).toBe(false);
  });

  it("starts at a typed time, but not over the next one", () => {
    panel({ type: "sound", id: "Morning" }, two);
    type("Starts at", "5");
    expect(last().sounds![0].start).toBe(2);
  });

  it("is not offered a copy where there is no room for one", () => {
    panel({ type: "sound", id: "Sea" }, two);
    expect(screen.queryByText("Duplicate")).toBeNull();
  });

  it("the only one can cover the whole video or not", () => {
    panel({ type: "sound", id: "Sea" }, made([song("Sea", 4, 5)]));
    fireEvent.click(screen.getByRole("switch", { name: "Whole video" }));
    expect(last().sounds![0]).toMatchObject({ start: 0, toEnd: true });
    cleanup();
    panel({ type: "sound", id: "Sea" }, last());
    fireEvent.click(screen.getByRole("switch", { name: "Whole video" }));
    expect(at(last(), "Sea")).toMatchObject({ globalStart: 0, length: 6 });
    expect(last().sounds![0].toEnd).toBeUndefined();
  });

  it("all are listed when nothing is selected", () => {
    panel(null, two);
    expect(screen.getByText("Songs")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Sea/ }));
    expect(onSelect).toHaveBeenCalledWith({ type: "sound", id: "Sea" });
    cleanup();
    panel(null, made());
    expect(screen.getByText("No music. Use Music in the toolbar.")).toBeTruthy();
  });
});

describe("audio on the timeline", () => {
  const onSoundMenu = vi.fn();
  const pane = (timeline: TimelineData, selection: any = null, more = {}) =>
    show(
      <TimelinePane {...({ timeline, projectDir: "C:/p", selection, pps: 40, onSelect, commit, onSoundMenu } as any)}
        {...Object.fromEntries(["onZoom", "setDraft", "onSegmentMenu", "onCueMenu", "onTextMenu", "onLaneMenu", "onAddText", "onMediaDrop", "onBrollDrop", "onAddLayer", "onMusicDrop", "onSoundDrop"].map((k) => [k, nothing])) as any} {...more} />,
    ).container;
  const block = (box: HTMLElement, id: string) => box.querySelector<HTMLElement>(`[data-sound="${id}"]`)!;

  it("each is a block where it plays, on its lane", () => {
    const box = pane(made());
    expect(block(box, "v").closest("[data-rowkey]")!.getAttribute("data-rowkey")).toBe("voice");
    expect(block(box, "o").closest("[data-rowkey]")!.getAttribute("data-rowkey")).toBe("audio:0");
    expect(["v", "w", "o"].map((id) => block(box, id).style.left)).toEqual(["40px", "400px", "400px"]);
    expect(block(box, "v").textContent).toBe("Walk to Falls");
  });

  it("pressing a voice selects it, not its clip, and a right-click opens its menu", () => {
    const box = pane(made());
    fireEvent.pointerDown(block(box, "v"), { button: 0 });
    act(() => void window.dispatchEvent(new Event("pointerup")));
    expect(onSelect.mock.calls).toEqual([[{ type: "sound", id: "v" }]]);
    fireEvent.contextMenu(block(box, "v"));
    expect(onSoundMenu.mock.calls[0][1]).toMatchObject({ id: "v", globalStart: 1 });
  });

  it("marks a voice that runs into the next one", () => {
    const box = pane(made([voice("v", { length: 12, duration: 12 }), voice("w", { link: undefined, start: 11 })]));
    expect(block(box, "v").title).toBe("This voice runs into the next one");
    expect(block(box, "v").className).toContain("ring-red-500");
    expect(block(box, "w").title).not.toContain("runs into");
  });

  it("songs are on the Music lane, and dragging one stops at the next", () => {
    const setDraft = vi.fn();
    document.elementFromPoint = () => null; // jsdom has none
    const box = pane(made([voice("v"), song("Morning", 0, 8), song("Sea", 10, 10, { toEnd: true })]), null, { setDraft });
    expect(["v", "Morning", "Sea"].map((id) => block(box, id).closest("[data-rowkey]")!.getAttribute("data-rowkey"))).toEqual(["voice", "music", "music"]);
    fireEvent.pointerDown(block(box, "Morning"), { button: 0, clientX: 0, clientY: 0 });
    act(() => void window.dispatchEvent(new MouseEvent("pointermove", { clientX: 5 * 40, clientY: 0, altKey: true })));
    expect(setDraft.mock.calls[0][0].sounds[1]).toMatchObject({ start: 2, track: -2 });
    act(() => void window.dispatchEvent(new Event("pointerup")));
  });

  it("audio dropped on the Music lane starts there", () => {
    const onMusicDrop = vi.fn();
    const box = pane(made(), null, { onMusicDrop });
    const drop = new Event("drop", { bubbles: true, cancelable: true });
    Object.assign(drop, { clientX: 52 + 4 * 40, dataTransfer: { getData: () => "assets/audio/music/a.mp3", types: [] } });
    act(() => void box.querySelector('[data-rowkey="music"]')!.dispatchEvent(drop));
    expect(onMusicDrop).toHaveBeenCalledWith("assets/audio/music/a.mp3", expect.any(Number));
  });

  it("a lane says that audio can be dropped there only while it is empty", () => {
    expect(pane(made()).textContent).not.toContain("Drag audio here");
  });
});
