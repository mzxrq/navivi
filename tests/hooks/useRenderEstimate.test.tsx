// @vitest-environment jsdom
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const calls: string[] = [];
let needs = true;
let finishTest: (ok: boolean) => void = () => {};
vi.mock("../../src/services/sidecar", () => ({
  callSidecar: (mode: string) => {
    calls.push(mode);
    if (mode === "speed_test") return new Promise((r) => (finishTest = (ok) => ((needs = needs && !ok), r({ success: ok }))));
    return Promise.resolve({ success: true, total_seconds: 60, needs_speed_test: needs });
  },
}));

beforeEach(() => {
  vi.useFakeTimers();
  vi.resetModules();
  calls.length = 0;
  needs = true;
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});
const wait = () => act(async () => void (await vi.advanceTimersByTimeAsync(2000)));

it("measures a new PC once, then asks again", async () => {
  const { useRenderEstimate } = await import("../../src/hooks/useRenderEstimate");
  const { result, rerender } = renderHook(({ key }) => useRenderEstimate("p", true, key), { initialProps: { key: 1 } });
  await wait();
  expect(calls).toEqual(["estimate", "speed_test"]);
  expect(result.current.measuring).toBe(true);
  await act(async () => finishTest(true));
  expect(calls).toEqual(["estimate", "speed_test", "estimate"]);
  expect(result.current.measuring).toBe(false);
  rerender({ key: 2 });
  await wait();
  expect(calls.filter((c) => c === "speed_test")).toHaveLength(1);
});

it("shows the wide range when the measuring fails, and does not try again", async () => {
  const { useRenderEstimate } = await import("../../src/hooks/useRenderEstimate");
  const { result, rerender } = renderHook(({ key }) => useRenderEstimate("p", true, key), { initialProps: { key: 1 } });
  await wait();
  await act(async () => finishTest(false));
  rerender({ key: 2 });
  await wait();
  expect(result.current.measuring).toBe(false);
  expect(result.current.estimate?.total_seconds).toBe(60);
  expect(calls.filter((c) => c === "speed_test")).toHaveLength(1);
});

it("asks again after a render", async () => {
  needs = false;
  const { useRenderEstimate } = await import("../../src/hooks/useRenderEstimate");
  const { rerender } = renderHook(({ on }) => useRenderEstimate("p", on, 1), { initialProps: { on: true } });
  await wait();
  rerender({ on: false });
  rerender({ on: true });
  await wait();
  expect(calls).toEqual(["estimate", "estimate"]);
});
