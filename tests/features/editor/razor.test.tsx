// @vitest-environment jsdom
import { act, cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";

vi.mock("@tauri-apps/api/core", () => ({ convertFileSrc: (p: string) => p, invoke: async () => "" }));
vi.mock("../../../src/hooks/useBackgroundWork", () => ({ useBackground: () => ({ jobs: [], parts: [], left: [], failed: {}, errors: {} }), useWorkProgress: () => null }));
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ({ waypoints: [], settings: {}, metadata: {}, updateSettings: vi.fn(), setIsDirty: vi.fn() }) }));
vi.mock("../../../src/hooks/useUI", () => ({ useUI: () => ({ isRendering: false, showToast: vi.fn() }) }));

import { showGroup } from "../../../src/features/editor/Groups";
import { editClip } from "../../../src/features/editor/audio";
import { Inspector, SPEED_FIELD } from "../../../src/features/editor/Inspector";
import { player } from "../../../src/features/editor/player";
import { TimelinePane } from "../../../src/features/editor/TimelinePane";
import { emptyTimeline, layout, placedOverlays, splitOverlay, type TimelineData } from "../../../src/features/editor/model";

const seg = (id: string) => ({ id, label: id, kind: "custom", video: `${id}.mp4`, videoDuration: 10, trimIn: 0, trimOut: 10, fadeIntoNext: 0 });
const banner = (over = {}) => ({ id: "o", segmentId: "b", start: 2, end: 6, kind: "banner", path: "b.png", x: 0, y: 0, width: 9, height: 9, animIn: "fade", animOut: "slide", ...over });
const made = (): TimelineData => ({
  ...emptyTimeline(), segments: [seg("a"), seg("b")], overlays: [banner()],
  sounds: [{ id: "s", path: "s.mp3", label: "s", track: 0, start: 4, trimIn: 1, length: 8, duration: 20, volume: 1 }],
  texts: [{ id: "t", segmentId: "a", start: 1, end: 4, title: { text: "Hello" }, subtitle: { text: "" } }],
}) as unknown as TimelineData;

describe("splitOverlay", () => {
  const parts = (t: TimelineData | null) => placedOverlays(t!, layout(t!).placed).map((o) => [o.globalStart, o.globalEnd, o.animIn, o.animOut, o.trimIn]);
  it("comes in once and goes out once", () => {
    const t = splitOverlay(made(), "o", 14)!;
    expect(parts(t)).toEqual([[12, 14, "fade", undefined, undefined], [14, 16, undefined, "slide", undefined]]);
    expect(t.overlays![0].id).not.toBe(t.overlays![1].id);
  });
  it("a video goes on where it was cut, at the cut and not past its end", () => {
    const video = banner({ kind: "video", trimIn: 1, videoDuration: 4, end: 9 });
    expect(parts(splitOverlay({ ...made(), overlays: [video] } as any, "o", 13))).toEqual([[12, 13, "fade", undefined, 1], [13, 15, undefined, "slide", 2]]);
    expect(splitOverlay({ ...made(), overlays: [video] } as any, "o", 15.5)).toBeNull();
  });
  it("not near an edge, and not a walk's card", () => {
    expect([12.1, 15.9, 5].map((x) => splitOverlay(made(), "o", x))).toEqual([null, null, null]);
    expect(splitOverlay({ ...made(), overlays: [banner({ kind: "card", card: { clipStart: 0 } })] } as any, "o", 14)).toBeNull();
  });
});

it("the speed a clip already has changes nothing: a clip held longer than its picture stays so", () => {
  const t = { ...emptyTimeline(), segments: [{ id: "a", kind: "route", label: "", video: "a.mp4", videoDuration: 4, trimIn: 0, trimOut: 4, narrationOffset: 0, narrationTrimIn: 0, narrationTrimOut: 0, narrationDuration: 0, narrationVolume: 1, fadeIntoNext: 0, ownLength: true, heldLength: 7.5 }] } as unknown as TimelineData;
  expect(editClip(t, "a", { speed: 1 })).toBe(t);
  expect(editClip(t, "a", { speed: 2 }).segments[0]).toMatchObject({ speed: 2 });
});

describe("the razor on the timeline", () => {
  const commit = vi.fn(), onSelect = vi.fn(), setDraft = vi.fn(), nothing = vi.fn();
  beforeEach(() => {
    i18n.loadAndActivate({ locale: "en", messages: {} });
    vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
    document.elementFromPoint = () => null;
    [commit, onSelect, setDraft].forEach((f) => f.mockClear());
    player.set({ time: 0, playing: false });
  });
  afterEach(() => (cleanup(), vi.unstubAllGlobals()));

  const pane = (razor: boolean) =>
    render(
      <I18nProvider i18n={i18n}>
        <TimelinePane {...({ timeline: made(), projectDir: "C:/p", selection: null, pps: 40, onSelect, commit, setDraft, razor } as any)}
          {...Object.fromEntries(["onZoom", "onSegmentMenu", "onSoundMenu", "onCueMenu", "onTextMenu", "onOverlayMenu", "onJoinMenu", "onLaneMenu", "onAddText", "onMediaDrop", "onBrollDrop", "onAddLayer", "onMusicDrop", "onSoundDrop", "onRemoveClips"].map((k) => [k, nothing])) as any} />
      </I18nProvider>,
    ).container;
  const label = () => parseFloat((document.querySelector("[data-lane]")!.previousElementSibling as HTMLElement).style.width);
  const press = (el: Element, time: number, over = {}) => {
    const clientX = label() + time * 40;
    fireEvent.pointerDown(el, { button: 0, clientX, clientY: 0, ...over });
    act(() => void window.dispatchEvent(new MouseEvent("pointermove", { clientX: clientX + 80, clientY: 0 })));
    act(() => void window.dispatchEvent(new Event("pointerup")));
  };
  const cut = (what: string, time: number, over = {}) => {
    cleanup();
    commit.mockClear();
    press(pane(true).querySelector(what)!, time, over);
    return commit.mock.calls[0]?.[0] as TimelineData | undefined;
  };

  it("cuts a clip, a sound or a banner where it is clicked, and selects and drags nothing", () => {
    expect(cut('[data-clip="a"]', 3)!.segments.map((s) => [s.trimIn, s.trimOut])).toEqual([[0, 3], [3, 10], [0, 10]]);
    expect(cut("[data-sound]", 6)!.sounds!.map((s) => [s.start, s.length])).toEqual([[4, 2], [6, 6]]);
    expect(cut("[data-overlay]", 14)!.overlays!.map((o) => [o.start, o.end])).toEqual([[2, 4], [4, 6]]);
    expect(commit).toHaveBeenCalledTimes(1);
    expect(onSelect).not.toHaveBeenCalled();
    expect(setDraft).not.toHaveBeenCalled();
  });
  it("cuts at the playhead when that is near, not with Alt", () => {
    player.set({ time: 3 });
    expect(cut('[data-clip="a"]', 3.1)!.segments[0].trimOut).toBe(3);
    expect(cut('[data-clip="a"]', 3.1, { altKey: true })!.segments[0].trimOut).toBeCloseTo(3.1);
  });
  it("does nothing at an edge", () => {
    expect(cut('[data-clip="a"]', 0.2)).toBeUndefined();
    expect(onSelect).not.toHaveBeenCalled();
  });
  it("leaves titles and other mouse buttons alone", () => {
    press(pane(true).querySelector('[data-rowkey="text:0"] .cursor-grab')!, 2);
    expect(onSelect).toHaveBeenCalledWith({ type: "text", id: "t" });
    expect(cut('[data-clip="a"]', 3, { button: 2 })).toBeUndefined();
  });
  it("is off until it is turned on", () => {
    press(pane(false).querySelector('[data-clip="a"]') ?? document.querySelector('[data-rowkey="clips"] .cursor-grab')!, 3);
    expect(onSelect).toHaveBeenCalledWith({ type: "segment", id: "a" });
  });
  it("the speed field is an edit only when the speed changes, also with Enter", () => {
    showGroup("clip", "speed");
    const props: any = Object.fromEntries(["onSelect", "onDuplicate", "onRemoveSegment", "onRemoveCues", "onSaveSrt", "onRedrawOverlay", "onCardEdit", "voiceRedo"].map((k) => [k, nothing]));
    render(<I18nProvider i18n={i18n}><Inspector {...props} timeline={made()} selection={{ type: "segment", id: "a" }} total={20} commit={commit} /></I18nProvider>);
    const field = document.getElementById(SPEED_FIELD) as HTMLInputElement;
    field.focus();
    field.blur();
    expect(commit).not.toHaveBeenCalled();
    field.focus();
    fireEvent.change(field, { target: { value: "2" } });
    fireEvent.keyDown(field, { key: "Enter" });
    expect(commit.mock.calls[0][0].segments[0].speed).toBe(2);
  });
});
