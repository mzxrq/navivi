// @vitest-environment jsdom
import { useState } from "react";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";

const saved = vi.hoisted(() => new Map<string, unknown>());
vi.mock("../../../src/services/db", () => ({ db: { appSettings: { get: async (k: string) => saved.get(k), set: async (k: string, v: unknown) => void saved.set(k, v) } } }));

import { KeyframesPanel } from "../../../src/features/editor/KeyframesPanel";
import { getCardScope, setCardScope, useCardEdit } from "../../../src/features/editor/CardScopeSwitch";
import { emptyTimeline, type Overlay, type Segment, type Sound, type TextClip, type TimelineData } from "../../../src/features/editor/model";
import { player } from "../../../src/features/editor/player";
import type { Selection } from "../../../src/features/editor/TimelinePane";

const seg: Segment = { id: "a", label: "a", kind: "route", video: "a.mp4", videoDuration: 20, trimIn: 0, trimOut: 20, fadeIntoNext: 0 };
const banner = (over: Partial<Overlay> = {}): Overlay => ({ id: "o", segmentId: "a", start: 0, end: 10, kind: "image", path: "assets/video/cave.png", x: 500, y: 300, width: 400, height: 200, ...over });
const title: TextClip = { id: "t", segmentId: "a", start: 0, end: 10, title: { text: "Sandan-heki" }, subtitle: { text: "" } };
const song: Sound = { id: "m", path: "m.mp3", label: "bgm", track: -2, role: "music", start: 0, trimIn: 0, length: 20, duration: 60, volume: 0.4 };

let now: TimelineData;
const onClose = vi.fn();
function Harness({ first, selection, onCardEdit }: { first: TimelineData; selection: Selection; onCardEdit?: (id: string, patch: Partial<Overlay>) => void }) {
  const [timeline, setTimeline] = useState(first);
  now = timeline;
  return (
    <I18nProvider i18n={i18n}>
      <KeyframesPanel timeline={timeline} selection={selection} commit={setTimeline} onCardEdit={onCardEdit ?? (() => undefined)} onClose={onClose} />
    </I18nProvider>
  );
}
const open = (over: Partial<TimelineData>, selection: Selection) => render(<Harness first={{ ...emptyTimeline(), segments: [seg], ...over }} selection={selection} />);
const openBanner = (over: Partial<Overlay> = {}) => open({ overlays: [banner(over)] }, { type: "overlay", id: "o" });
const at = (time: number) => act(() => player.set({ time, playing: false }));
const row = (name: string) => within(screen.getByRole("group", { name }));
const press = (name: string, button: string) => fireEvent.click(row(name).getByRole("button", { name: button }));
const type = (label: string, value: number) => {
  const field = screen.getByRole("spinbutton", { name: label });
  fireEvent.change(field, { target: { value: String(value) } });
  fireEvent.blur(field);
};
const shown = (label: string) => (screen.getByRole("spinbutton", { name: label }) as HTMLInputElement).value;
const o = () => now.overlays![0];

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  at(2);
});
afterEach(() => {
  cleanup();
  onClose.mockReset();
  saved.clear();
});

describe("KeyframesPanel", () => {
  it("has the rows of what is selected, and its name", () => {
    openBanner();
    expect(screen.getAllByRole("group").map((g) => g.getAttribute("aria-label"))).toEqual(["Position", "Size", "Rotation", "Opacity"]);
    expect(screen.getByText("cave.png")).toBeTruthy();
    expect([shown("Position X"), shown("Position Y"), shown("Size"), shown("Rotation"), shown("Opacity")]).toEqual(["700", "400", "100", "0", "100"]);
    cleanup();
    open({ texts: [title] }, { type: "text", id: "t" });
    expect(screen.getByText("Sandan-heki")).toBeTruthy();
    cleanup();
    open({ sounds: [song] }, { type: "sound", id: "m" });
    expect(screen.getAllByRole("group").map((g) => g.getAttribute("aria-label"))).toEqual(["Volume"]);
    expect(shown("Volume")).toBe("40");
  });

  it("changes the whole time without keyframes, and only this time with some", () => {
    openBanner();
    expect(screen.getByText(/Press a diamond/)).toBeTruthy();
    type("Opacity", 50);
    expect(o()).toMatchObject({ opacity: 0.5 });
    expect(o().keys).toBeUndefined();
    press("Position", "Add a keyframe");
    expect(o().keys).toEqual({ position: [{ t: 2, v: [700, 400] }] });
    expect(screen.queryByText(/Press a diamond/)).toBeNull();
    at(6);
    type("Position X", 1000);
    expect(o().keys!.position).toEqual([{ t: 2, v: [700, 400] }, { t: 6, v: [1000, 400] }]);
    at(4);
    expect(shown("Position X")).toBe("850");
  });

  it("goes from one to the next, and takes one away", () => {
    openBanner({ keys: { size: [{ t: 1, v: [1] }, { t: 5, v: [2] }] } });
    press("Size", "Next keyframe");
    expect(player.time).toBe(5);
    expect(row("Size").getByRole<HTMLButtonElement>("button", { name: "Next keyframe" }).disabled).toBe(true);
    press("Size", "Remove this keyframe");
    expect(o().keys!.size).toHaveLength(1);
    press("Size", "Previous keyframe");
    expect(player.time).toBe(1);
    type("Size", 150);
    press("Size", "Remove this keyframe"); // the last one: it stays as large as it is
    expect(o()).toMatchObject({ width: 600, x: 400, y: 250 });
    expect(shown("Size")).toBe("150");
  });

  it("sets how it goes to the next one, with a curve of one's own", () => {
    openBanner({ keys: { size: [{ t: 1, v: [1] }, { t: 5, v: [2] }], opacity: [{ t: 0, v: [1] }] } });
    const speed = within(screen.getByRole("group", { name: "To the next keyframe" }));
    expect(speed.getByRole("button", { name: "Smooth" }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.queryByRole("slider")).toBeNull();
    fireEvent.click(speed.getByRole("button", { name: "Steady" }));
    expect(o().keys!.size![0].ease).toBe("steady");
    expect(o().keys!.opacity![0].ease).toBeUndefined(); // it has no next one
    fireEvent.click(speed.getByRole("button", { name: "Custom" }));
    expect(o().keys!.size![0].ease).toEqual([0.333, 0.333, 0.667, 0.667]); // from how it went
    const [start] = screen.getAllByRole("slider");
    fireEvent.keyDown(start, { key: "ArrowRight" });
    fireEvent.keyDown(start, { key: "ArrowDown" });
    expect(o().keys!.size![0].ease).toEqual([0.383, 0.283, 0.667, 0.667]);
    fireEvent.click(speed.getByRole("button", { name: "Smooth" }));
    expect(o().keys!.size![0]).not.toHaveProperty("ease");
    at(7);
    expect(screen.queryByRole("group", { name: "To the next keyframe" })).toBeNull();
  });

  it("removes them all and keeps what shows now", () => {
    openBanner({ keys: { position: [{ t: 0, v: [700, 400], ease: "steady" }, { t: 4, v: [900, 400] }], rotation: [{ t: 0, v: [15] }] } });
    fireEvent.click(screen.getByRole("button", { name: "Remove all keyframes" }));
    expect(o()).toMatchObject({ x: 600, y: 300, rotation: 15 });
    expect(o().keys).toBeUndefined();
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(onClose).toHaveBeenCalled();
  });

  it("holds the ends when the playhead is outside", () => {
    openBanner({ start: 3, end: 6 });
    at(10);
    press("Opacity", "Add a keyframe");
    expect(o().keys!.opacity).toEqual([{ t: 3, v: [1] }]);
  });
});

describe("a keyframe on a card", () => {
  const apply = vi.fn();
  const Edit = ({ patch }: { patch: Partial<Overlay> }) => {
    const [edit, question] = useCardEdit(apply);
    return <I18nProvider i18n={i18n}><button onClick={() => edit("o", patch)}>change</button>{question}</I18nProvider>;
  };
  const change = () => fireEvent.click(screen.getByText("change"));
  const patch = { keys: { size: [{ t: 0, v: [1] }] } };

  it("asks once whether it is for all walks, and keeps the answer", async () => {
    render(<Edit patch={{ x: 5 }} />);
    await act(async () => undefined);
    change();
    expect(apply).toHaveBeenLastCalledWith("o", { x: 5 }, "leg");
    expect(screen.queryByRole("dialog")).toBeNull();
    cleanup();
    render(<Edit patch={patch} />);
    change();
    expect(apply).toHaveBeenCalledTimes(1);
    expect(within(screen.getByRole("dialog")).getByText("You can change this later in Settings.")).toBeTruthy();
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "All legs" }));
    expect(apply).toHaveBeenLastCalledWith("o", patch, "all");
    expect(getCardScope()).toBe("all");
    expect(saved.get("card_keys_asked")).toBe(true);
    change();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(apply).toHaveBeenCalledTimes(3);
    act(() => setCardScope("leg", false));
  });
});
