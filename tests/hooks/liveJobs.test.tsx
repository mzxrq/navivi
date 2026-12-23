// @vitest-environment jsdom
import { act, renderHook } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

const m = vi.hoisted(() => ({ stage: vi.fn<(config: string, mode: string) => Promise<string>>(), dir: "" }));
vi.mock("../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ({ metadata: { directory_path: m.dir }, waypoints: [], settings: {}, timeline: {} }) }));
vi.mock("../../src/hooks/useUI", () => ({ useUI: () => ({ showToast: vi.fn(), isRendering: false }) }));
vi.mock("../../src/services/sidecar", () => ({ runStage: (config: string, mode: string) => m.stage(config, mode) }));

import { useStopRegen } from "../../src/hooks/useStopRegen";

let n = 0;
beforeEach(() => {
  m.dir = `C:/p${n++}`;
  m.stage.mockReset().mockResolvedValue('{"success": true}');
});
const ask = async (leg: number) => {
  const { result } = renderHook(() => useStopRegen());
  await act(async () => result.current.makeLive(leg));
};

it("makes a walk's live plan once, without touching its video", async () => {
  await ask(9);
  await ask(9);
  await ask(10);
  expect(m.stage.mock.calls.map((c) => c[1])).toEqual(["leg 9 --live", "leg 10 --live"]);
});

it("does not try a failed one again, but does one that was stopped", async () => {
  vi.spyOn(console, "warn").mockImplementation(() => undefined);
  m.stage.mockRejectedValueOnce("No internet connection");
  await ask(1);
  await ask(1);
  expect(m.stage).toHaveBeenCalledTimes(1);
  m.stage.mockRejectedValueOnce("Process was cancelled");
  await ask(2);
  await ask(2);
  expect(m.stage).toHaveBeenCalledTimes(3);
});
