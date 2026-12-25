// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";

const m = vi.hoisted(() => ({ updateSettings: vi.fn() }));
vi.mock("@tauri-apps/api/core", () => ({ convertFileSrc: (p: string) => p, invoke: async () => "" }));
vi.mock("../../../src/hooks/useInstalledFonts", async (original) => ({ ...(await original<object>()), useInstalledFonts: () => ({ all: [], downloaded: [], language: {} }) }));
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ({ waypoints: [], settings: {}, metadata: {}, updateSettings: m.updateSettings, setIsDirty: vi.fn() }) }));
vi.mock("../../../src/hooks/useUI", () => ({ useUI: () => ({ showToast: vi.fn() }) }));

import { Inspector } from "../../../src/features/editor/Inspector";
import { showGroup } from "../../../src/features/editor/Groups";
import { emptyTimeline, type Overlay, type Segment, type TextClip, type TimelineData } from "../../../src/features/editor/model";

const clip = (id: string): Segment => ({ id, label: id, kind: "custom", video: `${id}.mp4`, videoDuration: 10, trimIn: 0, trimOut: 10, fadeIntoNext: 0 });
const title = (over: Partial<TextClip> = {}): TextClip => ({ id: "t", segmentId: "a", start: 0.5, end: 5, kicker: { text: "Wakayama" }, title: { text: "Seaside walk" }, subtitle: { text: "" }, position: "bottom", align: "left", ...over });
const banner: Overlay = { id: "o", segmentId: "a", start: 1, end: 3, kind: "image", path: "o.png", x: 10, y: 20, width: 100, height: 50, animIn: "fade" };
const film = (text = title(), more: TextClip[] = []): TimelineData => ({ ...emptyTimeline(), segments: [clip("a"), clip("b")], texts: [text, ...more], overlays: [banner] });

const commit = vi.fn();
const last = (): TimelineData => commit.mock.calls[commit.mock.calls.length - 1][0];
const text = () => last().texts[0];
const panel = (timeline = film(), selection: object = { type: "text", id: "t" }) =>
  render(
    <I18nProvider i18n={i18n}>
      <Inspector {...({ timeline, selection, total: 20, commit, onSelect: vi.fn(), onDuplicate: vi.fn(), onRemoveSegment: vi.fn(), onRemoveCues: vi.fn(), onSaveSrt: vi.fn(), onRedrawOverlay: vi.fn(), onCardEdit: vi.fn() } as any)} />
    </I18nProvider>,
  );
const box = (name: string) => screen.getByRole("textbox", { name }) as HTMLInputElement;
const groups = () => screen.getAllByRole("button").filter((b) => b.hasAttribute("aria-expanded") && b.closest("h4"));
const opened = () => groups().filter((b) => b.getAttribute("aria-expanded") === "true").map((b) => b.textContent);
const openIt = (name: string) => fireEvent.click(groups().find((b) => b.textContent!.startsWith(name))!);
const row = (label: string) => [...document.querySelectorAll("span")].find((s) => s.textContent === label)!.parentElement!;
const type = (el: HTMLElement, value: string) => (fireEvent.change(el, { target: { value } }), fireEvent.blur(el));
const pickLine = (name: string) => fireEvent.click(within(screen.getByRole("group", { name: "Text" })).getByText(name));

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
  commit.mockClear();
  m.updateSettings.mockClear();
  showGroup("title", "look");
  showGroup("clip", "trim");
  showGroup("banner", "position");
});
afterEach(() => (cleanup(), vi.unstubAllGlobals()));

describe("a title's panel", () => {
  it("has its three texts together at the top, also for a title without a location line", () => {
    panel();
    expect(["Location line", "Title", "Subtitle"].map((n) => box(n).value)).toEqual(["Wakayama", "Seaside walk", ""]);
    expect(box("Subtitle").placeholder).toBe("Not shown");
    type(box("Subtitle"), "By the sea");
    expect(text().subtitle).toEqual({ text: "By the sea" });
    cleanup();
    panel(film(title({ kicker: undefined })));
    type(box("Location line"), "Shirahama");
    expect(text().kicker).toEqual({ text: "Shirahama" });
  });

  it("leaves out the location line of a title that is part of its clip's picture", () => {
    panel(film(title({ kicker: undefined, burned_in: true })));
    expect(screen.queryByRole("textbox", { name: "Location line" })).toBeNull();
    expect(box("Title").value).toBe("Seaside walk");
  });

  it("shows the settings of the line picked in the boxes or the tabs", () => {
    panel();
    const spacing = () => within(row("Letter spacing")).getByRole("spinbutton");
    type(spacing(), "7");
    expect([text().title.style, text().kicker!.style]).toEqual([{ letter_spacing: 7 }, undefined]);
    pickLine("Location line");
    type(spacing(), "8");
    expect([text().title.style, text().kicker!.style]).toEqual([undefined, { letter_spacing: 8 }]);
    fireEvent.focus(box("Subtitle"));
    type(spacing(), "9");
    expect(text().subtitle).toEqual({ text: "", style: { letter_spacing: 9 } });
  });

  it("has five groups, one open at a time, each with a short summary when closed", () => {
    panel();
    expect(groups().map((b) => b.textContent)).toEqual(["Look", "AnimationPop in", "PositionBottom left", "Box behindOff", "Timing0:00.5 – 0:05.0"]);
    openIt("Position");
    expect(opened()).toEqual(["Position"]);
    expect(groups()[0].textContent).toMatch(/^LookSize \d+$/);
    openIt("Position");
    expect(opened()).toEqual([]);
    cleanup();
    showGroup("title", "timing");
    panel(film(title({ position: undefined, align: undefined, box: { color: "#000000", opacity: 0.5, height: 100 } })));
    expect(groups().map((b) => b.textContent).slice(2, 4)).toEqual(["PositionMiddle", "Box behindOn"]);
    expect(opened()).toEqual(["Timing"]); // stays as it was for the next title
  });

  it("writes the same data as before from every group", () => {
    panel();
    type(within(row("Space above")).getByRole("spinbutton"), "12");
    expect(text().title.margin_top).toBe(12);
    openIt("Animation");
    type(row("Appears after").querySelector("input")!, "1.5");
    expect(text().title.delay).toBe(1.5);
    openIt("Position");
    fireEvent.click(screen.getByRole("button", { name: "Top" }));
    expect(text().position).toBe("top");
    fireEvent.click(screen.getByRole("button", { name: "Center" }));
    expect(text().align).toBeUndefined();
    type(within(row("Distance from bottom")).getByRole("spinbutton"), "80");
    expect(text().margin_v).toBe(80);
    type(within(row("Distance from left")).getByRole("spinbutton"), "90");
    expect(text().margin_h).toBe(90);
    openIt("Box behind");
    fireEvent.click(screen.getByRole("switch", { name: "Show a box" }));
    expect(text().box).toMatchObject({ height: expect.any(Number) });
    openIt("Timing");
    type(row("End").querySelector("input")!, "6");
    expect(text()).toMatchObject({ start: 0.5, end: 6 });
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(last().texts).toEqual([]);
  });

  it("shares its look with the others of its kind", () => {
    panel(film(title({ kind: "place" }), [title({ id: "u", kind: "place", title: { text: "Cave" }, position: "top" }), title({ id: "w", position: "top" })]));
    openIt("Position");
    fireEvent.click(screen.getByText("Apply to all place names"));
    expect(last().texts.map((x) => [x.title.text, x.position])).toEqual([["Seaside walk", "bottom"], ["Cave", "bottom"], ["Seaside walk", "top"]]);
    expect(m.updateSettings.mock.calls[0][0].place_label_look).toMatchObject({ position: "bottom", align: "left" });
  });

  it("resets the style of the picked line only", () => {
    const styled = { style: { letter_spacing: 3 }, animation: "fade" as const, delay: 1, margin_top: 5 };
    panel(film(title({ kicker: { text: "Wakayama", ...styled }, title: { text: "Seaside walk", ...styled } })));
    fireEvent.click(screen.getByText("Reset style"));
    expect([text().title, text().kicker]).toEqual([{ text: "Seaside walk" }, { text: "Wakayama", ...styled }]);
    pickLine("Subtitle");
    expect(screen.queryByText("Reset style")).toBeNull();
  });
});

describe("the same groups elsewhere", () => {
  it("a clip has Trim, Speed and Transition", () => {
    panel(film(), { type: "segment", id: "a" });
    expect(groups().map((b) => b.textContent)).toEqual(["Trim", "Speed1×", "TransitionNone"]);
    openIt("Speed");
    fireEvent.click(screen.getByText("2×"));
    expect(last().segments[0].speed).toBe(2);
    expect(groups()[0].textContent).toBe("Trim10.0 s");
  });

  it("a banner has Animation, Position and size, Layer and Timing", () => {
    panel(film(), { type: "overlay", id: "o" });
    expect(groups().map((b) => b.textContent)).toEqual(["AnimationFade · At once", "Position and size", "Layer", "Timing0:01.0 – 0:03.0"]);
    type(within(row("X")).getByRole("spinbutton"), "33");
    expect(last().overlays![0].x).toBe(33);
    openIt("Animation");
    fireEvent.click(within(screen.getByRole("group", { name: "Goes out" })).getByText("Slide"));
    expect(last().overlays![0].animOut).toBe("slide");
    openIt("Timing");
    type(row("End").querySelector("input")!, "4");
    expect(last().overlays![0].end).toBe(4);
  });

  it("a banner that is cut off says so while its Timing is closed", () => {
    const long = film();
    long.overlays = [{ ...banner, end: 14 }];
    panel(long, { type: "overlay", id: "o" });
    expect(opened()).toEqual(["Position and size"]);
    expect(screen.getAllByText("Hidden past the end of its clip.")).toHaveLength(1);
    openIt("Timing");
    expect(screen.getAllByText("Hidden past the end of its clip.")).toHaveLength(1);
  });
});
