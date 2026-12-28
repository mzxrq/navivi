// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";

vi.mock("@tauri-apps/api/core", () => ({ convertFileSrc: (p: string) => p, invoke: async () => "" }));

import { OverlayLayer } from "../../../src/features/editor/overlays";
import { TextOverlay } from "../../../src/features/editor/Preview";
import { emptyTimeline, layout, placedTexts, type Overlay, type Segment, type TextClip, type TimelineData } from "../../../src/features/editor/model";
import { player } from "../../../src/features/editor/player";

// The frame is 960 x 540 on the screen: half of 1920 x 1080.
const seg: Segment = { id: "a", label: "a", kind: "route", video: "a.mp4", videoDuration: 20, trimIn: 0, trimOut: 20, fadeIntoNext: 0 };
const banner = (over: Partial<Overlay> = {}): Overlay => ({ id: "o", segmentId: "a", start: 0, end: 10, kind: "image", path: "o.png", x: 500, y: 300, width: 400, height: 200, ...over });
const title = (over: Partial<TextClip> = {}): TextClip => ({ id: "t", segmentId: "a", start: 0, end: 10, title: { text: "Cave" }, subtitle: { text: "" }, ...over });
const film = (over: Partial<TimelineData>): TimelineData => ({ ...emptyTimeline(), segments: [seg], ...over });
const commit = vi.fn();
const last = (): TimelineData => commit.mock.calls[commit.mock.calls.length - 1][0];

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(540);
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue({ left: 0, top: 0, right: 960, bottom: 540, width: 960, height: 540, x: 0, y: 0, toJSON: () => "" });
  act(() => player.set({ time: 4, playing: false }));
});
afterEach(() => {
  cleanup();
  commit.mockReset();
  vi.restoreAllMocks();
});

const layer = (o: Overlay, onCardEdit?: () => void) =>
  render(<I18nProvider i18n={i18n}><OverlayLayer timeline={film({ overlays: [o] })} projectDir="p" selection={{ type: "overlay", id: "o" }} onSelect={vi.fn()} commit={commit} onCardEdit={onCardEdit} /></I18nProvider>);
const drag = (el: Element, from: [number, number], to: [number, number], over: object = {}) => {
  fireEvent.pointerDown(el, { button: 0, clientX: from[0], clientY: from[1] });
  act(() => void window.dispatchEvent(new MouseEvent("pointermove", { clientX: to[0], clientY: to[1], ...over })));
  act(() => void window.dispatchEvent(new MouseEvent("pointerup", { clientX: to[0], clientY: to[1], ...over })));
};
const body = () => document.querySelector("[data-handles]")!;
const corner = () => document.querySelector("[data-corner=se]")!;
const turn = () => screen.getByRole("button", { name: "Rotation" });

describe("an overlay on the video", () => {
  it("is moved, sized about its middle and turned, one change each", () => {
    layer(banner());
    drag(body(), [350, 200], [390, 220]);
    expect(last().overlays![0]).toMatchObject({ x: 580, y: 340, width: 400 });
    // Its middle is at 350, 200 on the screen; the corner at 450, 250.
    drag(corner(), [450, 250], [550, 300]);
    expect(last().overlays![0]).toMatchObject({ x: 300, y: 200, width: 800, height: 400 });
    drag(turn(), [350, 120], [450, 200]);
    expect(last().overlays![0].rotation).toBe(90);
    drag(turn(), [350, 120], [360, 120], { shiftKey: true });
    expect(last().overlays![0].rotation).toBeUndefined(); // steps of 15
    expect(commit).toHaveBeenCalledTimes(4);
  });

  it("commits nothing for a click, and does not get smaller than can be grabbed", () => {
    layer(banner());
    drag(body(), [350, 200], [350, 200]);
    expect(commit).not.toHaveBeenCalled();
    drag(corner(), [450, 250], [350, 200]);
    expect(last().overlays![0].width).toBeGreaterThanOrEqual(24);
  });

  it("sets a keyframe at the playhead when the property has some, and shows the way it goes", () => {
    layer(banner({ keys: { position: [{ t: 0, v: [700, 400] }, { t: 8, v: [900, 400] }] } }));
    expect(document.querySelectorAll("[data-path] path")).toHaveLength(3); // the line and two diamonds
    drag(body(), [400, 200], [420, 210]);
    expect(last().overlays![0]).toMatchObject({ x: 500, y: 300, keys: { position: [{ t: 0 }, { t: 4, v: [840, 420] }, { t: 8 }] } });
  });

  it("shows no way with one keyframe, and hands a card's change to the editor", () => {
    const onCardEdit = vi.fn();
    layer(banner({ kind: "card", card: { name: "next", by: "none", states: {}, trace: "", clipStart: 0, drawn: [400, 200] }, keys: { position: [{ t: 0, v: [700, 400] }] } }), onCardEdit);
    expect(document.querySelector("[data-path]")).toBeNull();
    drag(body(), [350, 200], [370, 200]);
    expect(commit).not.toHaveBeenCalled();
    expect(onCardEdit).toHaveBeenCalledWith("o", { keys: { position: [{ t: 0, v: [700, 400] }, { t: 4, v: [740, 400] }] } });
  });
});

describe("a title on the video", () => {
  const show = (x: TextClip, selected = true) => {
    const t = film({ texts: [x] });
    const onSelect = vi.fn();
    render(
      <I18nProvider i18n={i18n}>
        <TextOverlay timeline={t} texts={placedTexts(t, layout(t).placed)} covers={new Map()} projectDir="p" selection={selected ? { type: "text", id: "t" } : null} onSelect={onSelect} commit={commit} />
      </I18nProvider>,
    );
    return onSelect;
  };
  it("is picked with a click and moved from where its settings put it", () => {
    const onSelect = show(title(), false);
    expect(document.querySelector("[data-handles]")).toBeNull();
    fireEvent.pointerDown(screen.getByText("Cave"), { button: 0 });
    expect(onSelect).toHaveBeenCalledWith({ type: "text", id: "t" });
    cleanup();
    show(title());
    drag(body(), [480, 270], [500, 260]);
    expect(last().texts[0].rest).toEqual({ position: [40, -20] });
  });
  it("is drawn moved, turned and sized as a whole, and as before without any of it", () => {
    show(title({ rest: { position: [96, 0], size: [2], rotation: [30], opacity: [0.5] } }), false);
    const whole = screen.getByText("Cave").closest<HTMLElement>("[data-moved]")!;
    expect(whole.style.transform).toContain("rotate(30deg) scale(2)");
    expect(whole.style.opacity).toBe("0.5");
    cleanup();
    show(title(), false);
    expect(document.querySelector("[data-moved]")).toBeNull();
  });
});
