// @vitest-environment jsdom
import { useState } from "react";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";

vi.mock("@tauri-apps/api/core", () => ({ convertFileSrc: (p: string) => p, invoke: async () => "" }));
vi.mock("../../../src/hooks/useBackgroundWork", () => ({ useBackground: () => ({ jobs: [], parts: [], left: [], failed: {}, errors: {} }), useWorkProgress: () => null }));
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ({ waypoints: [], settings: {}, metadata: {}, updateSettings: vi.fn(), setIsDirty: vi.fn() }) }));
vi.mock("../../../src/hooks/useUI", () => ({ useUI: () => ({ isRendering: false, showToast: vi.fn() }) }));

import { emptyTimeline, type TimelineData } from "../../../src/features/editor/model";
import { player } from "../../../src/features/editor/player";
import { SoundLevels } from "../../../src/features/editor/SoundLevels";
import { type Selection, TimelinePane } from "../../../src/features/editor/TimelinePane";

const PPS = 40;
const seg = (id: string) => ({ id, label: id, kind: "custom", video: `${id}.mp4`, videoDuration: 10, trimIn: 0, trimOut: 10, fadeIntoNext: 0 });
const made = (over = {}): TimelineData => ({ ...emptyTimeline(), segments: [seg("a"), seg("b")], ...over }) as unknown as TimelineData;
const banner = (over = {}) => ({ id: "o", segmentId: "b", start: 2, end: 8, kind: "banner", path: "b.png", x: 0, y: 0, width: 9, height: 9, keys: { size: [{ t: 1, v: [1] }, { t: 3, v: [2] }] }, ...over });
const sound = (over = {}) => ({ id: "s", path: "s.mp3", label: "s", track: 0, start: 4, trimIn: 1, length: 8, duration: 20, volume: 0.5, ...over });

const onCardEdit = vi.fn(), onSelect = vi.fn(), nothing = vi.fn();
let kept: TimelineData;
let commits = 0;
function Harness({ first, selection }: { first: TimelineData; selection: Selection }) {
  const [timeline, commit] = useState(first);
  const [draft, setDraft] = useState<TimelineData | null>(null);
  kept = timeline;
  return (
    <I18nProvider i18n={i18n}>
      <TimelinePane {...({ timeline: draft ?? timeline, projectDir: "C:/p", selection, pps: PPS, onSelect, commit: (t: TimelineData) => (commits++, commit(t)), setDraft, onCardEdit } as any)}
        {...Object.fromEntries(["onZoom", "onSegmentMenu", "onSoundMenu", "onCueMenu", "onTextMenu", "onOverlayMenu", "onJoinMenu", "onLaneMenu", "onAddText", "onMediaDrop", "onBrollDrop", "onAddLayer", "onMusicDrop", "onSoundDrop", "onRemoveClips"].map((k) => [k, nothing])) as any} />
    </I18nProvider>
  );
}
const show = (t: TimelineData, selection: Selection) => render(<Harness first={t} selection={selection} />);
const lane = (key: string) => document.querySelector<HTMLElement>(`[data-rowkey="${key}"]`)!;
const marks = () => screen.queryAllByRole("button", { name: /^Keyframe at/ });
const drag = (el: Element, dx: number, dy = 0, x = 0) => {
  fireEvent.pointerDown(el, { button: 0, clientX: x, clientY: 0 });
  act(() => void window.dispatchEvent(new MouseEvent("pointermove", { clientX: x + dx, clientY: dy })));
  act(() => void window.dispatchEvent(new Event("pointerup")));
};
const line = () => document.querySelector("[data-volume-line]")!;
const HIGH = 44; // px of the taller sound lane's block

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
  document.elementFromPoint = () => null;
  [onCardEdit, onSelect].forEach((f) => f.mockClear());
  commits = 0;
  player.set({ time: 0, playing: false });
});
afterEach(() => (cleanup(), vi.unstubAllGlobals()));

describe("the keyframes of what is selected", () => {
  it("are in its lane, which is taller then", () => {
    const t = made({ overlays: [banner()] });
    show(t, null);
    const low = parseFloat(lane("video:0").style.height);
    expect(marks()).toHaveLength(0);
    cleanup();
    show(t, { type: "overlay", id: "o" });
    expect(parseFloat(lane("video:0").style.height)).toBeGreaterThan(low);
    expect(marks().map((m) => m.style.left)).toEqual([`${13 * PPS}px`, `${15 * PPS}px`]);
  });

  it("go there with a click and to another time with a drag, not past the item's ends", () => {
    show(made({ overlays: [banner()] }), { type: "overlay", id: "o" });
    drag(marks()[1], 0);
    expect(player.time).toBe(15);
    expect(commits).toBe(0);
    drag(marks()[1], 2 * PPS);
    expect(kept.overlays![0].keys!.size!.map((k) => k.t)).toEqual([1, 5]);
    drag(marks()[1], 90 * PPS);
    expect(kept.overlays![0].keys!.size!.map((k) => k.t)).toEqual([1, 6]);
    expect(commits).toBe(2);
    expect(onSelect).not.toHaveBeenCalled();
  });

  it("of a card go where changes to cards go", () => {
    show(made({ overlays: [banner({ kind: "card", card: { name: "next", by: "none", states: {}, trace: "", clipStart: 0, drawn: [9, 9] } })] }), { type: "overlay", id: "o" });
    drag(marks()[0], PPS);
    expect(commits).toBe(0);
    expect(onCardEdit).toHaveBeenCalledWith("o", { keys: { size: [{ t: 2, v: [1] }, { t: 3, v: [2] }] } });
  });

  it("does not show one that was cut off", () => {
    show(made({ texts: [{ id: "t", segmentId: "a", start: 1, end: 4, title: { text: "Hello" }, subtitle: { text: "" }, keys: { opacity: [{ t: -1, v: [0] }, { t: 2, v: [1] }] } }] }), { type: "text", id: "t" });
    expect(marks()).toHaveLength(1);
  });
});

describe("the volume line", () => {
  it("is on the selected sound, and moves the whole volume without points", () => {
    show(made({ sounds: [sound()] }), null);
    expect(line()).toBeNull();
    cleanup();
    show(made({ sounds: [sound()] }), { type: "sound", id: "s" });
    drag(line(), 0, -HIGH / 4);
    expect(kept.sounds![0].volume).toBeCloseTo(0.75, 2);
    drag(line(), 0, -900);
    expect(kept.sounds![0].volume).toBe(1);
    expect(kept.sounds![0].keys).toBeUndefined();
  });

  it("goes to 150 % for a voice", () => {
    show(made({ sounds: [sound({ track: -1, role: "voice", volume: 1 })] }), { type: "sound", id: "s" });
    drag(line(), 0, -900);
    expect(kept.sounds![0].volume).toBe(1.5);
  });

  it("gets a point with a double-click, which moves both ways", () => {
    show(made({ sounds: [sound()] }), { type: "sound", id: "s" });
    fireEvent.doubleClick(line(), { clientX: 76 + 6 * PPS });
    const [first] = kept.sounds![0].keys!.volume!;
    expect(first.v).toEqual([0.5]);
    const x = first.t;
    drag(marks()[0], PPS, HIGH / 4);
    expect(kept.sounds![0].keys!.volume).toEqual([{ t: expect.closeTo(x + 1, 2), v: [expect.closeTo(0.25, 2)] }]);
  });

  it("between two points moves both, and leaves the others", () => {
    const volume = [{ t: 1, v: [1] }, { t: 3, v: [0.5] }, { t: 5, v: [0.5] }, { t: 8, v: [1] }];
    show(made({ sounds: [sound({ keys: { volume } })] }), { type: "sound", id: "s" });
    const left = document.querySelector<HTMLElement>('[data-lane="sound"]')!.getBoundingClientRect().left;
    drag(line(), 0, HIGH / 4, left + 76 + 7 * PPS); // file second 4
    expect(kept.sounds![0].keys!.volume!.map((k) => +k.v[0].toFixed(2))).toEqual([1, 0.25, 0.25, 1]);
  });

  it("shows and sets its value now in the volume setting", () => {
    let t = made({ sounds: [sound({ keys: { volume: [{ t: 1, v: [0] }, { t: 5, v: [1], ease: "steady" }] } })] });
    player.set({ time: 8, playing: false }); // file second 5
    render(<I18nProvider i18n={i18n}><SoundLevels timeline={t} id="s" commit={(next) => (t = next)} /></I18nProvider>);
    const slider = screen.getByRole("slider", { name: "Volume" }) as HTMLInputElement;
    expect(slider.value).toBe("1");
    fireEvent.change(slider, { target: { value: "0.6" } });
    fireEvent.pointerUp(slider);
    fireEvent.keyUp(slider);
    expect(t.sounds![0].keys!.volume![1]).toMatchObject({ t: 5, v: [0.6] });
    expect(t.sounds![0].volume).toBe(0.5);
  });
});

it("Delete on a diamond takes that keyframe away, not the item", () => {
  const all = vi.fn();
  window.addEventListener("keydown", all);
  show(made({ overlays: [banner()] }), { type: "overlay", id: "o" });
  fireEvent.keyDown(marks()[0], { key: "Delete" });
  expect(kept.overlays![0].keys!.size!.map((k) => k.t)).toEqual([3]);
  expect(all).not.toHaveBeenCalled();
  window.removeEventListener("keydown", all);
});
