// @vitest-environment jsdom
import { renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const m = vi.hoisted(() => ({ hud: {} as Record<string, unknown>, call: vi.fn(), set: vi.fn(), read: vi.fn() }));
const card = { name: "next", by: "none", states: { "0": "a.png" }, trace: "C:/p/leg.cards.json", clipStart: 0, drawn: [400, 200] };
const overlay = { id: "o", segmentId: "s", start: 0, end: 5, track: 1, kind: "card", path: "a.png", x: 30, y: 40, width: 400, height: 200, card };
vi.mock("../../../src/hooks/useWorkspace", () => ({
  useWorkspace: () => ({ settings: { hud: m.hud }, metadata: { directory_path: "C:/p" }, saveProject: vi.fn().mockResolvedValue(undefined), setTimeline: m.set, timeline: { overlays: [overlay] } }),
}));
vi.mock("@tauri-apps/plugin-fs", () => ({ readTextFile: m.read }));
vi.mock("../../../src/hooks/useUI", () => ({ useUI: () => ({ showToast: vi.fn() }) }));
vi.mock("../../../src/services/sidecar", () => ({ callSidecar: m.call }));
vi.mock("../../../src/features/editor/player", () => ({ refreshMedia: vi.fn() }));

import { useCardRedraw } from "../../../src/features/editor/useCardRedraw";

beforeEach(() => {
  m.call.mockReset().mockResolvedValue({ success: true });
  m.set.mockReset();
  m.read.mockReset().mockResolvedValue(JSON.stringify({ cards: [{ name: "next", width: 300, height: 120 }] }));
});

describe("useCardRedraw", () => {
  it("redraws once per change of hud.cards, never on mount", async () => {
    m.hud = { cards: { look: "bold" } };
    const { rerender } = renderHook(() => useCardRedraw());
    await new Promise((r) => setTimeout(r, 20));
    expect(m.call).not.toHaveBeenCalled();
    m.hud = { cards: { look: "glass" } };
    rerender();
    await waitFor(() => expect(m.call).toHaveBeenCalledTimes(1));
    expect(m.call).toHaveBeenCalledWith("redraw_cards", { job_config: "C:/p/job_config.json" });
    m.hud = { cards: { look: "glass" } };
    rerender();
    await new Promise((r) => setTimeout(r, 20));
    expect(m.call).toHaveBeenCalledTimes(1);
  });

  it("gives the card the size its .cards.json reports after a redraw, keeping x and y", async () => {
    m.hud = { cards: { look: "bold" } };
    const { rerender } = renderHook(() => useCardRedraw());
    m.hud = { cards: { look: "bold", next: { number: false } } };
    rerender();
    await waitFor(() => expect(m.set).toHaveBeenCalledTimes(1));
    const next = m.set.mock.calls[0][0]({ overlays: [overlay] }).overlays[0];
    expect(next).toMatchObject({ x: 30, y: 40, width: 300, height: 120 });
    expect(next.card.drawn).toEqual([300, 120]);
    const resized = m.set.mock.calls[0][0]({ overlays: [{ ...overlay, width: 500 }] }).overlays[0];
    expect(resized).toMatchObject({ width: 500, height: 200 });
  });
});
