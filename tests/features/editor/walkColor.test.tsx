// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";

const m = vi.hoisted(() => ({ update: vi.fn(), dirty: vi.fn(), waypoints: [] as any[] }));
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ({ settings: { line_color: [1, 2, 3] }, waypoints: m.waypoints, updateWaypoint: m.update, setIsDirty: m.dirty, updateSettings: vi.fn() }) }));

import { Inspector } from "../../../src/features/editor/Inspector";
import { currentWalks } from "../../../src/features/editor/live/livePage";
import { emptyTimeline, type Segment } from "../../../src/features/editor/model";
import { useLineColorDraft } from "../../../src/utils/lineColorDraft";

const clip = (video: string, over: Partial<Segment> = {}): Segment =>
  ({ id: "s", label: "s", kind: "waypoint", video: `assets/video/route/${video}`, videoDuration: 10, trimIn: 0, trimOut: 10, audioOffset: 0, volume: 1, muted: false, fadeIntoNext: 0, ...over }) as Segment;
const Draft = () => <span data-testid="draft">{JSON.stringify(useLineColorDraft())}</span>;
const panel = (seg: Segment) =>
  render(
    <I18nProvider i18n={i18n}>
      <Draft />
      <Inspector {...({ timeline: { ...emptyTimeline(), segments: [seg] }, selection: { type: "segment", id: "s" }, onSelect: vi.fn(), commit: vi.fn(), onDuplicate: vi.fn(), onRemoveSegment: vi.fn(), onRemoveCues: vi.fn(), onSaveSrt: vi.fn() } as any)} />
    </I18nProvider>,
  );

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  m.update.mockReset();
  m.waypoints = [{ id: "a", name: "A" }, { id: "b", name: "B" }, { id: "c", name: "C" }];
});
afterEach(cleanup);

describe("Line color in the video editor", () => {
  it("changes the stop the walk leaves", () => {
    panel(clip("02_waypoint_02_C.mp4"));
    expect(screen.getByText("Line color")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Red"));
    expect(m.update).toHaveBeenCalledWith("b", { lineColor: [239, 68, 68] });
    expect(screen.queryByText("Use route color")).toBeNull();
  });

  it("offers the route color back for a stop with its own", () => {
    m.waypoints[1].lineColor = [9, 9, 9];
    panel(clip("02_waypoint_02_C_cont2_padded.mp4"));
    fireEvent.click(screen.getByText("Use route color"));
    expect(m.update).toHaveBeenCalledWith("b", { lineColor: undefined });
  });

  it("shows a dragged color at once and saves it once", () => {
    const { container } = panel(clip("02_waypoint_02_C.mp4"));
    const input = container.querySelector<HTMLInputElement>('input[type="color"]')!;
    for (const value of ["#010203", "#040506"]) fireEvent.input(input, { target: { value } });
    expect(screen.getByTestId("draft").textContent).toBe(JSON.stringify({ id: "b", color: [4, 5, 6] }));
    expect(m.update).not.toHaveBeenCalled();
    act(() => void input.dispatchEvent(new Event("change", { bubbles: true })));
    expect(m.update.mock.calls).toEqual([["b", { lineColor: [4, 5, 6] }]]);
    expect(screen.getByTestId("draft").textContent).toBe("null");
  });

  it("is not there for other clips, the user's own footage or a clip from before the stops changed", () => {
    for (const seg of [clip("04_attraction_01_B.mp4"), clip("mine.mp4", { replacedFrom: "assets/video/route/02_waypoint_02_C.mp4" }), clip("02_waypoint_02_Old name.mp4")]) {
      panel(seg);
      expect(screen.queryByText("Line color")).toBeNull();
      cleanup();
    }
  });
});

it("keeps only the walks the timeline plays, at the stops they were made for", () => {
  const walk = (leg: number) => ({ leg, color: [1, 2, 3] as [number, number, number], recorded: false, plan: null });
  const all = [walk(1), walk(2), walk(3)];
  expect(currentWalks(all, [clip("02_waypoint_01_B.mp4"), clip("02_waypoint_02_Old name.mp4")], m.waypoints).map((w) => w.leg)).toEqual([1]);
});
