// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";

vi.mock("@tauri-apps/api/core", () => ({ convertFileSrc: (p: string) => p, invoke: async () => "" }));
vi.mock("../../../src/hooks/useBackgroundWork", () => ({ useBackground: () => ({ jobs: [], parts: [], left: [], failed: {}, errors: {} }), useWorkProgress: () => null }));
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ({ waypoints: [], settings: {}, metadata: {}, updateSettings: vi.fn(), setIsDirty: vi.fn() }) }));
vi.mock("../../../src/hooks/useUI", () => ({ useUI: () => ({ isRendering: false, showToast: vi.fn() }) }));

import { moveSentence, partsOf, sentenceShift } from "../../../src/features/editor/audio";
import { Inspector } from "../../../src/features/editor/Inspector";
import { player } from "../../../src/features/editor/player";
import { TimelinePane } from "../../../src/features/editor/TimelinePane";
import { emptyTimeline, layout, type Sound, type TimelineData } from "../../../src/features/editor/model";

const sentences = [{ text: "First one.", start: 0, end: 2, pieces: [0] }, { text: "Second one.", start: 2.5, end: 4.5, pieces: [0] }, { text: "Third one.", start: 5, end: 7, pieces: [1, 2] }];
const voice = (over: Partial<Sound> = {}): Sound => ({ id: "v", path: "v.wav", label: "v", track: -1, role: "voice", link: { clip: "a", at: 1 }, trimIn: 0, length: 7.2, duration: 7.2, volume: 1, sentences, ...over });
const made = (over: Partial<Sound> = {}): TimelineData => ({
  ...emptyTimeline(), sounds: [voice(over)],
  segments: [{ id: "a", label: "a", kind: "route", video: "a.mp4", videoDuration: 20, trimIn: 0, trimOut: 20, fadeIntoNext: 0, gen: "[1]", voiceFile: "v" }],
  subtitles: [{ id: "c", voice: "v", start: 2.5, end: 4.5, text: "Second one." }],
});
const moved = () => moveSentence(made(), "v", 1, 3.8);

const commit = vi.fn(), onSelect = vi.fn(), run = vi.fn(), setDraft = vi.fn(), onSoundMenu = vi.fn(), nothing = vi.fn();
const last = (): TimelineData => commit.mock.calls[commit.mock.calls.length - 1][0];
const show = (ui: React.ReactElement) => render(<I18nProvider i18n={i18n}>{ui}</I18nProvider>);
const panel = (sentence?: number, timeline = made(), redo: any = { run, busy: false }) =>
  show(<Inspector timeline={timeline} selection={{ type: "sound", id: "v", sentence }} total={layout(timeline).total} commit={commit} onSelect={onSelect} onDuplicate={nothing} onRemoveSegment={nothing} onRemoveCues={nothing} onSaveSrt={nothing} onRedrawOverlay={nothing} onCardEdit={nothing} voiceRedo={() => redo} />);
const starts = () => screen.getByRole("textbox", { name: "Starts" }) as HTMLInputElement;

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
  document.elementFromPoint = () => null; // jsdom has none
  [commit, onSelect, run, setDraft, onSoundMenu].forEach((f) => f.mockClear());
  player.set({ time: 0, playing: false });
});
afterEach(() => (cleanup(), vi.unstubAllGlobals()));

describe("the panel of a voice with sentences", () => {
  it("lists the whole voice and each sentence with its length", () => {
    panel();
    expect(screen.getByRole("button", { name: "Whole voice" }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.getAllByText(/^\d\.\d s$/).map((x) => x.textContent)).toEqual(["7.0 s", "2.0 s", "2.0 s", "2.0 s"]);
    fireEvent.click(screen.getByRole("button", { name: "Second one." }));
    expect(onSelect).toHaveBeenLastCalledWith({ type: "sound", id: "v", sentence: 1 });
    cleanup();
    panel(1);
    expect(screen.getByRole("button", { name: "Second one." }).getAttribute("aria-pressed")).toBe("true");
    fireEvent.click(screen.getByRole("button", { name: "Whole voice" }));
    expect(onSelect).toHaveBeenLastCalledWith({ type: "sound", id: "v", sentence: undefined });
  });

  it("plays only what is listened to", () => {
    panel();
    fireEvent.click(within(screen.getByRole("group", { name: "Second one." })).getByRole("button", { name: "Listen" }));
    expect([player.time, player.playing]).toEqual([3.5, true]);
    act(() => player.set({ time: 5 }));
    expect(player.playing).toBe(true);
    act(() => player.set({ time: 5.52 }));
    expect(player.playing).toBe(false);
    act(() => player.set({ time: 1, playing: true })); // played from elsewhere: not stopped
    act(() => player.set({ time: 6 }));
    expect(player.playing).toBe(true);
  });

  it("moves a sentence by 0.1 s, to a typed time, and back", () => {
    panel(1);
    expect(starts().value).toBe("3.50");
    expect(screen.getByText("In its place")).toBeTruthy();
    expect(screen.queryByText("Reset")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "0.1 s earlier" }));
    expect(sentenceShift(last(), "v", 1)).toBe(-0.1);
    fireEvent.click(screen.getByRole("button", { name: "0.1 s later" }));
    expect(sentenceShift(last(), "v", 1)).toBe(0.1);
    fireEvent.change(starts(), { target: { value: "3.83" } });
    fireEvent.blur(starts());
    expect(sentenceShift(last(), "v", 1)).toBe(0.33);
    cleanup();
    panel(1, last());
    expect(screen.getByText("0.33 s later")).toBeTruthy();
    fireEvent.click(screen.getByText("Reset"));
    expect(partsOf(last(), "v")).toHaveLength(1);
  });

  it("moves the whole voice", () => {
    panel(undefined, moved());
    expect(screen.getByText("In its place")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "0.1 s later" }));
    expect(last().sounds!.map((s) => s.link!.at)).toEqual([1.1, 3.9, 6.1]);
    cleanup();
    panel(undefined, last());
    expect(screen.getByText("0.1 s later")).toBeTruthy();
    fireEvent.click(screen.getByText("Reset"));
    expect(last().sounds!.map((s) => s.link!.at)).toEqual([1, 3.8, 6]);
  });

  it("does not know the own place of a voice that is on no clip", () => {
    panel(undefined, made({ link: undefined, start: 4 }));
    for (const text of ["In its place", "Reset"]) expect(screen.queryByText(text)).toBeNull();
  });

  it("says that a subtitle goes along only where one does", () => {
    panel(1);
    expect(screen.getByText("Its subtitle moves with it.")).toBeTruthy();
    cleanup();
    panel(0);
    expect(screen.queryByText("Its subtitle moves with it.")).toBeNull();
  });

  it("makes the picked sentence again, and says which others that makes", () => {
    panel(0);
    const note = screen.getByText("These sentences were recorded together.").parentElement!;
    expect(note.textContent).toContain("Second one.");
    fireEvent.click(screen.getByText("Regenerate"));
    expect(run).toHaveBeenLastCalledWith([0]);
    cleanup();
    panel(2);
    expect(screen.queryByText("These sentences were recorded together.")).toBeNull();
    fireEvent.click(screen.getByText("Regenerate"));
    expect(run).toHaveBeenLastCalledWith([1, 2]);
    cleanup();
    panel();
    fireEvent.click(screen.getByText("Regenerate"));
    expect(run).toHaveBeenLastCalledWith([]);
  });

  it("does not offer what cannot be made, or not now", () => {
    panel(0, made(), null);
    expect(screen.queryByText("Regenerate")).toBeNull();
    cleanup();
    panel(0, made({ sentences: sentences.map(({ pieces: _p, ...s }) => s) }));
    expect(screen.queryByText("Regenerate")).toBeNull();
    cleanup();
    panel(0, made(), { run, busy: true });
    expect((screen.getByText("Regenerate").closest("button") as HTMLButtonElement).disabled).toBe(true);
  });

  it("removes the picked sentence, or all of them", () => {
    panel(1);
    fireEvent.click(screen.getByText("Remove"));
    expect(partsOf(last(), "v").map((s) => [s.trimIn, s.length])).toEqual([[0, 2.5], [5, 2.2]]);
    cleanup();
    panel(undefined, moved());
    fireEvent.click(screen.getByText("Remove"));
    expect(last().sounds).toEqual([]);
  });

  it("is still there when its first sentence was removed", () => {
    panel(0);
    fireEvent.click(screen.getByText("Remove"));
    const t = last();
    cleanup();
    panel(1, t);
    fireEvent.click(screen.getByRole("button", { name: "0.1 s later" }));
    expect(sentenceShift(last(), "v", 1)).toBe(0.1);
  });

  it("without sentences is as it was", () => {
    panel(undefined, made({ sentences: undefined }));
    for (const text of ["Starts after", "Length", "Play from"]) expect(screen.getByText(text)).toBeTruthy();
    expect(screen.queryByText("Whole voice")).toBeNull();
  });
});

describe("a voice with sentences on its lane", () => {
  const pane = (timeline = made(), sentence?: number | null) =>
    show(
      <TimelinePane {...({ timeline, projectDir: "C:/p", selection: sentence === null ? null : { type: "sound", id: "v", sentence }, pps: 40, onSelect, commit, onSoundMenu, setDraft } as any)}
        {...Object.fromEntries(["onZoom", "onSegmentMenu", "onCueMenu", "onTextMenu", "onLaneMenu", "onAddText", "onMediaDrop", "onBrollDrop", "onAddLayer", "onMusicDrop", "onSoundDrop"].map((k) => [k, nothing])) as any} />,
    ).container;
  const blocks = (box: HTMLElement) => [...box.querySelectorAll<HTMLElement>("[data-sentence]")];
  const press = (el: HTMLElement, dx = 0) => {
    fireEvent.pointerDown(el, { button: 0, clientX: 0, clientY: 0 });
    if (dx) act(() => void window.dispatchEvent(new MouseEvent("pointermove", { clientX: dx * 40, clientY: 0, altKey: true })));
    act(() => void window.dispatchEvent(new Event("pointerup")));
  };

  it("is a block with its words for each sentence", () => {
    const box = pane(made(), null);
    expect(blocks(box).map((x) => [x.textContent, x.style.left])).toEqual([["First one.", "40px"], ["Second one.", "140px"], ["Third one.", "240px"]]);
    cleanup();
    expect(blocks(pane(moved(), null)).map((x) => x.style.left)).toEqual(["40px", "152px", "240px"]);
  });

  it("is all selected by the first click, then one sentence", () => {
    press(blocks(pane(made(), null))[1]);
    expect(onSelect.mock.calls).toEqual([[{ type: "sound", id: "v" }]]);
    cleanup();
    const box = pane();
    expect(blocks(box).every((x) => x.className.includes("ring-2"))).toBe(true);
    press(blocks(box)[1]);
    expect(onSelect).toHaveBeenLastCalledWith({ type: "sound", id: "v", sentence: 1 });
    cleanup();
    const one = pane(made(), 1);
    expect(blocks(one).map((x) => x.className.includes("bg-navi"))).toEqual([false, true, false]);
    press(blocks(one)[2]);
    expect(onSelect).toHaveBeenLastCalledWith({ type: "sound", id: "v", sentence: 2 });
    press(blocks(one)[1]);
    expect(onSelect).toHaveBeenLastCalledWith(null);
  });

  it("drags what is selected", () => {
    const drawn = () => setDraft.mock.calls[0][0].sounds.map((s: Sound) => +s.link!.at.toFixed(2));
    press(blocks(pane())[1], 0.3);
    expect(drawn()).toEqual([1.3]);
    cleanup();
    setDraft.mockClear();
    press(blocks(pane(made(), 1))[1], 0.3);
    expect(drawn()).toEqual([1, 3.8, 6]);
  });

  it("keeps the picked sentence when its menu opens", () => {
    const box = pane(made(), 1);
    fireEvent.contextMenu(blocks(box)[1]);
    expect(onSelect).not.toHaveBeenCalled();
    fireEvent.contextMenu(blocks(box)[2]);
    expect(onSelect).toHaveBeenLastCalledWith({ type: "sound", id: "v", sentence: 2 });
    expect(onSoundMenu.mock.calls[1][1]).toMatchObject({ id: "v" });
  });
});
