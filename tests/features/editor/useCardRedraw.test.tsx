// @vitest-environment jsdom
import { renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const m = vi.hoisted(() => ({ hud: {} as Record<string, unknown>, call: vi.fn() }));
vi.mock("../../../src/hooks/useWorkspace", () => ({
  useWorkspace: () => ({ settings: { hud: m.hud }, metadata: { directory_path: "C:/p" }, saveProject: vi.fn().mockResolvedValue(undefined), setTimeline: vi.fn() }),
}));
vi.mock("../../../src/hooks/useUI", () => ({ useUI: () => ({ showToast: vi.fn() }) }));
vi.mock("../../../src/services/sidecar", () => ({ callSidecar: m.call }));
vi.mock("../../../src/features/editor/player", () => ({ refreshMedia: vi.fn() }));

import { useCardRedraw } from "../../../src/features/editor/useCardRedraw";

beforeEach(() => { m.call.mockReset().mockResolvedValue({ success: true }); });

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
});
